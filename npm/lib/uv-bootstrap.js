"use strict";

const { createHash } = require("node:crypto");
const { chmodSync, existsSync, mkdirSync, renameSync, writeFileSync } = require("node:fs");
const { homedir } = require("node:os");
const path = require("node:path");
const { gunzipSync } = require("node:zlib");

const DEFAULT_UV_RELEASE_BASES = [
  "https://github.com/astral-sh/uv/releases/latest/download",
];

function getKnownUvCandidates(platform = process.platform, homeDir = homedir(), env = process.env) {
  const binName = platform === "win32" ? "uv.exe" : "uv";
  const dirs = [];

  if (env.UV_INSTALL_DIR) dirs.push(env.UV_INSTALL_DIR);
  if (env.XDG_BIN_HOME) dirs.push(env.XDG_BIN_HOME);
  if (env.XDG_DATA_HOME) dirs.push(path.join(env.XDG_DATA_HOME, "..", "bin"));
  dirs.push(path.join(homeDir, ".local", "bin"));
  dirs.push(path.join(homeDir, ".cargo", "bin"));
  if (platform !== "win32") {
    dirs.push("/opt/homebrew/bin", "/usr/local/bin");
  }

  return dirs.map((dir) => path.join(dir, binName));
}

function findInstalledUv(options = {}) {
  const check = typeof options.probe === "function" ? options.probe : null;
  const exists = typeof options.existsSync === "function" ? options.existsSync : existsSync;
  if (!check) throw new Error("findInstalledUv requires a probe function");

  if (check("uv", ["--version"])) {
    return "uv";
  }

  for (const candidate of getKnownUvCandidates(options.platform, options.homeDir, options.env)) {
    if (exists(candidate) && check(candidate, ["--version"])) {
      return candidate;
    }
  }

  return null;
}

function resolveUvInstallDir(homeDir = homedir(), env = process.env) {
  if (env.UV_INSTALL_DIR) return path.resolve(env.UV_INSTALL_DIR);
  if (env.XDG_BIN_HOME) return path.resolve(env.XDG_BIN_HOME);
  if (env.XDG_DATA_HOME) return path.resolve(env.XDG_DATA_HOME, "..", "bin");
  return path.join(homeDir, ".local", "bin");
}

function detectRuntimeGlibcVersion() {
  if (typeof process.report?.getReport !== "function") return null;
  try {
    return process.report.getReport()?.header?.glibcVersionRuntime || null;
  } catch {
    return null;
  }
}

function meetsGlibcVersion(version, minMajor, minMinor) {
  if (!version || typeof version !== "string") return false;
  const parts = version.trim().split(".");
  const major = Number.parseInt(parts[0], 10);
  const minor = Number.parseInt(parts[1] || "0", 10);
  if (!Number.isFinite(major) || !Number.isFinite(minor)) return false;
  return major > minMajor || (major === minMajor && minor >= minMinor);
}

function getUvArchiveName(
  platform = process.platform,
  arch = process.arch,
  glibcVersion = detectRuntimeGlibcVersion(),
) {
  if (platform === "linux") {
    if (arch === "x64") {
      return meetsGlibcVersion(glibcVersion, 2, 17)
        ? "uv-x86_64-unknown-linux-gnu.tar.gz"
        : "uv-x86_64-unknown-linux-musl.tar.gz";
    }
    if (arch === "arm64") {
      return meetsGlibcVersion(glibcVersion, 2, 28)
        ? "uv-aarch64-unknown-linux-gnu.tar.gz"
        : "uv-aarch64-unknown-linux-musl.tar.gz";
    }
    return null;
  }
  if (platform === "darwin") {
    if (arch === "arm64") return "uv-aarch64-apple-darwin.tar.gz";
    if (arch === "x64") return "uv-x86_64-apple-darwin.tar.gz";
    return null;
  }
  return null;
}

function readTarString(buf, start, length) {
  const slice = buf.subarray(start, start + length);
  const zero = slice.indexOf(0);
  return slice.subarray(0, zero === -1 ? length : zero).toString("utf8");
}

function parseTarEntries(tarBuffer) {
  const entries = [];
  let offset = 0;
  let paxPath = null;
  let gnuLongName = null;

  while (offset + 512 <= tarBuffer.length) {
    const header = tarBuffer.subarray(offset, offset + 512);
    if (header.every((byte) => byte === 0)) break;

    const rawName = readTarString(header, 0, 100);
    const sizeOctal = readTarString(header, 124, 12).trim();
    const size = sizeOctal ? Number.parseInt(sizeOctal, 8) : 0;
    const typeFlag = String.fromCharCode(header[156] || 48);
    const prefix = readTarString(header, 345, 155);
    const defaultName = prefix ? `${prefix}/${rawName}` : rawName;
    const dataStart = offset + 512;
    const dataEnd = dataStart + size;
    const nextOffset = dataStart + Math.ceil(size / 512) * 512;
    if (dataEnd > tarBuffer.length) {
      throw new Error("Truncated tar entry while unpacking uv");
    }
    const payload = tarBuffer.subarray(dataStart, dataEnd);

    if (typeFlag === "L") {
      gnuLongName = payload.toString("utf8").replace(/\0+$/, "");
    } else if (typeFlag === "x") {
      const paxText = payload.toString("utf8");
      for (const line of paxText.split("\n")) {
        const eq = line.indexOf("=");
        if (eq > 0 && line.slice(0, eq).endsWith(" path")) {
          paxPath = line.slice(eq + 1);
        }
      }
    } else {
      const name = paxPath || gnuLongName || defaultName;
      paxPath = null;
      gnuLongName = null;
      if (typeFlag === "0" || typeFlag === "\0") {
        entries.push({ name, data: payload });
      }
    }

    offset = nextOffset;
  }

  return entries;
}

function parseSha256Sum(text) {
  const match = String(text || "").trim().match(/^([0-9a-fA-F]{64})(?:\s|$)/);
  return match ? match[1].toLowerCase() : null;
}

function extractUvFromTarGz(tgzBuffer, targetDir, expectedSha256) {
  if (expectedSha256) {
    const actual = createHash("sha256").update(tgzBuffer).digest("hex");
    if (actual !== expectedSha256.toLowerCase()) {
      throw new Error(`uv archive checksum mismatch: expected ${expectedSha256}, got ${actual}`);
    }
  }

  const tarBuffer = gunzipSync(tgzBuffer);
  const entries = parseTarEntries(tarBuffer);
  mkdirSync(targetDir, { recursive: true });

  const installed = [];
  for (const entry of entries) {
    const base = path.posix.basename(entry.name);
    if (base !== "uv" && base !== "uvx") continue;
    const finalPath = path.join(targetDir, base);
    const tempPath = path.join(targetDir, `.${base}.tmp-${process.pid}-${Date.now()}`);
    writeFileSync(tempPath, entry.data, { mode: 0o755 });
    chmodSync(tempPath, 0o755);
    renameSync(tempPath, finalPath);
    installed.push(finalPath);
  }

  if (!installed.some((p) => path.basename(p) === "uv")) {
    throw new Error("Downloaded uv archive did not contain the uv binary");
  }
  return installed;
}

async function installUvViaNodeFetch(options = {}) {
  const fetchImpl = options.fetch || globalThis.fetch;
  if (typeof fetchImpl !== "function") return null;

  const platform = options.platform || process.platform;
  const arch = options.arch || process.arch;
  const glibcVersion = Object.hasOwn(options, "glibcVersion")
    ? options.glibcVersion
    : detectRuntimeGlibcVersion();
  const archiveName = getUvArchiveName(platform, arch, glibcVersion);
  if (!archiveName) return null;

  const installDir = resolveUvInstallDir(options.homeDir, options.env);
  const bases = options.releaseBases || DEFAULT_UV_RELEASE_BASES;

  for (const base of bases) {
    try {
      const shaResp = await fetchImpl(`${base}/${archiveName}.sha256`, { redirect: "follow" });
      if (!shaResp.ok) continue;
      const expectedSha = parseSha256Sum(await shaResp.text());
      if (!expectedSha) continue;

      const binResp = await fetchImpl(`${base}/${archiveName}`, { redirect: "follow" });
      if (!binResp.ok) continue;
      const archiveBytes = Buffer.from(await binResp.arrayBuffer());
      extractUvFromTarGz(archiveBytes, installDir, expectedSha);
      return installDir;
    } catch {
      // Try next base URL or shell fallback.
    }
  }

  return null;
}

function getUvShellInstallPlan(platform = process.platform, probe) {
  const check = typeof probe === "function" ? probe : () => false;

  if (platform === "win32") {
    return {
      command: "powershell",
      args: [
        "-NoProfile",
        "-ExecutionPolicy",
        "ByPass",
        "-Command",
        "irm https://astral.sh/uv/install.ps1 | iex",
      ],
    };
  }

  if (check("curl", ["--version"])) {
    return {
      command: "sh",
      args: ["-c", "curl -LsSf https://astral.sh/uv/install.sh | sh"],
    };
  }

  if (check("wget", ["--version"])) {
    return {
      command: "sh",
      args: ["-c", "wget -qO- https://astral.sh/uv/install.sh | sh"],
    };
  }

  return null;
}

module.exports = {
  DEFAULT_UV_RELEASE_BASES,
  detectRuntimeGlibcVersion,
  extractUvFromTarGz,
  findInstalledUv,
  getKnownUvCandidates,
  getUvArchiveName,
  getUvShellInstallPlan,
  installUvViaNodeFetch,
  meetsGlibcVersion,
  parseSha256Sum,
  parseTarEntries,
  resolveUvInstallDir,
};
