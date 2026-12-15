import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import {
  appendFileSync,
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { gzipSync } from "node:zlib";

const require = createRequire(import.meta.url);
const {
  buildChildEnv,
  formatMissingRuntimeMessage,
  getKnownUvCandidates,
  normalizeArgs,
  runCli,
} = require("../lib/launcher.js");
const { buildInstallArgs, bundledPlan } = require("../lib/bundled-runtime.js");
const {
  extractUvFromTarGz,
  getUvArchiveName,
  getUvShellInstallPlan,
  installUvViaNodeFetch,
  parseSha256Sum,
} = require("../lib/uv-bootstrap.js");

function isolated(t) {
  const home = mkdtempSync(joinPath(tmpdir(), "exergy-launcher-test-"));
  t.after(() => rmSync(home, { recursive: true, force: true }));
  return home;
}

const joinPath = path.join;

function makeTarGz(files) {
  const blocks = [];
  for (const [name, content] of Object.entries(files)) {
    const data = Buffer.from(content);
    const header = Buffer.alloc(512, 0);
    header.write(name, 0, Math.min(name.length, 100), "utf8");
    header.write("0000755\0", 100, 8, "ascii");
    header.write("0000000\0", 108, 8, "ascii");
    header.write("0000000\0", 116, 8, "ascii");
    header.write(data.length.toString(8).padStart(11, "0") + "\0", 124, 12, "ascii");
    header.write("00000000000\0", 136, 12, "ascii");
    header.fill(0x20, 148, 156);
    header.write("0", 156, 1, "ascii");
    header.write("ustar\0", 257, 6, "ascii");
    header.write("00", 263, 2, "ascii");
    let sum = 0;
    for (let i = 0; i < 512; i++) sum += header[i];
    header.write(sum.toString(8).padStart(6, "0") + "\0 ", 148, 8, "ascii");
    blocks.push(header);
    if (data.length > 0) {
      blocks.push(data);
      const rem = data.length % 512;
      if (rem !== 0) blocks.push(Buffer.alloc(512 - rem, 0));
    }
  }
  blocks.push(Buffer.alloc(1024, 0));
  return gzipSync(Buffer.concat(blocks));
}

test("normalizeArgs defaults bare and flag-first invocations to setup", () => {
  assert.deepEqual(normalizeArgs([]), ["setup"]);
  assert.deepEqual(normalizeArgs(["--project", "."]), ["setup", "--project", "."]);
  assert.deepEqual(normalizeArgs(["--help"]), ["--help"]);
  assert.deepEqual(normalizeArgs(["-h"]), ["-h"]);
  assert.deepEqual(normalizeArgs(["doctor", "--strict"]), ["doctor", "--strict"]);
});

test("uses four local peer wheels and the local installer, all verified", () => {
  const args = buildInstallArgs();
  assert.equal(args.filter((arg) => arg === "--with").length, 4);
  assert.match(args.at(-1), /exergy_lab-0\.3\.4rc2-py3-none-any\.whl$/);
  assert.ok(args.includes("copy"));
});

test("rejects a missing manifest and a tampered bundled wheel", (t) => {
  const home = isolated(t);
  assert.throws(() => buildInstallArgs(home), /manifest\.json/);
  cpSync(new URL("../wheels", import.meta.url), home, { recursive: true });
  appendFileSync(joinPath(home, "exergy_lab-0.3.4rc2-py3-none-any.whl"), "tampered");
  assert.throws(() => buildInstallArgs(home), /checksum failed/);
});

test("selects glibc vs musl uv archives accurately on Linux and macOS", () => {
  assert.equal(getUvArchiveName("linux", "x64", "2.36"), "uv-x86_64-unknown-linux-gnu.tar.gz");
  assert.equal(getUvArchiveName("linux", "x64", null), "uv-x86_64-unknown-linux-musl.tar.gz");
  assert.equal(getUvArchiveName("linux", "x64", "2.16"), "uv-x86_64-unknown-linux-musl.tar.gz");
  assert.equal(getUvArchiveName("linux", "arm64", "2.31"), "uv-aarch64-unknown-linux-gnu.tar.gz");
  assert.equal(getUvArchiveName("linux", "arm64", "2.27"), "uv-aarch64-unknown-linux-musl.tar.gz");
  assert.equal(getUvArchiveName("darwin", "arm64", null), "uv-aarch64-apple-darwin.tar.gz");
  assert.equal(getUvArchiveName("darwin", "x64", null), "uv-x86_64-apple-darwin.tar.gz");
});

test("installUvViaNodeFetch bootstraps uv without curl or wget and verifies sha256", async (t) => {
  const home = isolated(t);
  const tgz = makeTarGz({
    "uv-x86_64-unknown-linux-gnu/uv": "#!/bin/sh\necho uv\n",
    "uv-x86_64-unknown-linux-gnu/uvx": "#!/bin/sh\necho uvx\n",
  });
  const sha = createHash("sha256").update(tgz).digest("hex");
  const base = "https://example.test/uv";

  const installedDir = await installUvViaNodeFetch({
    platform: "linux",
    arch: "x64",
    glibcVersion: "2.36",
    homeDir: home,
    env: {},
    releaseBases: [base],
    async fetch(url) {
      if (url === `${base}/uv-x86_64-unknown-linux-gnu.tar.gz.sha256`) {
        return { ok: true, text: async () => `${sha}  uv-x86_64-unknown-linux-gnu.tar.gz\n` };
      }
      if (url === `${base}/uv-x86_64-unknown-linux-gnu.tar.gz`) {
        return { ok: true, arrayBuffer: async () => tgz };
      }
      return { ok: false };
    },
  });

  const expectedDir = joinPath(home, ".local", "bin");
  assert.equal(installedDir, expectedDir);
  assert.equal(readFileSync(joinPath(expectedDir, "uv"), "utf8"), "#!/bin/sh\necho uv\n");
  assert.equal(readFileSync(joinPath(expectedDir, "uvx"), "utf8"), "#!/bin/sh\necho uvx\n");
  assert.equal(parseSha256Sum(`${sha}  uv.tar.gz\n`), sha);
  assert.throws(() => extractUvFromTarGz(tgz, expectedDir, "0".repeat(64)), /checksum mismatch/);
});

test("runCli bootstraps uv via Node fetch on Linux without curl/wget and installs bundled RC2", async (t) => {
  const home = isolated(t);
  const runtime = joinPath(home, "runtime");
  const expectedUv = getKnownUvCandidates("linux", home, {})[0];
  const tgz = makeTarGz({
    "uv-x86_64-unknown-linux-gnu/uv": "fake-uv",
    "uv-x86_64-unknown-linux-gnu/uvx": "fake-uvx",
  });
  const sha = createHash("sha256").update(tgz).digest("hex");

  let installedRuntime = false;
  let errOut = "";
  const calls = [];
  const plan = bundledPlan(["version"], { EXERGY_LAB_NPM_HOME: runtime }, () => false, "linux", home);
  const scripts = path.dirname(plan.command);

  const code = await runCli(["version"], {
    platform: "linux",
    arch: "x64",
    glibcVersion: "2.36",
    homeDir: home,
    env: { EXERGY_LAB_NPM_HOME: runtime, PATH: "/usr/bin" },
    async fetch(url) {
      if (url.endsWith(".sha256")) return { ok: true, text: async () => `${sha}  uv.tar.gz\n` };
      return { ok: true, arrayBuffer: async () => tgz };
    },
    probe(cmd) {
      if (cmd === expectedUv) return existsSync(expectedUv);
      if (path.basename(cmd) === "python3") return installedRuntime;
      return false;
    },
    stderr: { write(msg) { errOut += msg; } },
    spawnSync(cmd, args, opts) {
      calls.push({ cmd, args, env: opts?.env });
      if (cmd === expectedUv) {
        mkdirSync(scripts, { recursive: true });
        for (const name of [
          "exergy-lab",
          "quantity-quality-mcp",
          "exergy-ledger-mcp",
          "exergy-mcp",
          "information-physics-mcp",
          "python3",
        ]) {
          writeFileSync(joinPath(scripts, name), "");
        }
        installedRuntime = true;
        return { status: 0 };
      }
      return { status: 0 };
    },
  });

  assert.equal(code, 0);
  assert.match(errOut, /installing uv automatically/i);
  assert.equal(calls.length, 2);
  assert.equal(calls[0].cmd, expectedUv);
  assert.equal(calls[0].args[0], "tool");
  assert.match(calls[0].args.at(-1), /exergy_lab-0\.3\.4rc2-py3-none-any\.whl$/);
  assert.ok(calls[0].env.PATH.startsWith(path.dirname(expectedUv)));
  assert.equal(calls[1].cmd, plan.command);
  assert.deepEqual(calls[1].args, ["version"]);
});

test("runCli respects EXERGY_LAB_NO_AUTO_INSTALL=1 and never falls back to stale global Python", async (t) => {
  let errOut = "";
  const probes = [];
  const code = await runCli(["version"], {
    env: { EXERGY_LAB_NPM_HOME: isolated(t), EXERGY_LAB_NO_AUTO_INSTALL: "1" },
    existsSync: () => false,
    probe(command) { probes.push(command); return false; },
    spawnSync() { assert.fail("must not launch"); },
    stderr: { write(msg) { errOut += msg; } },
  });
  assert.equal(code, 1);
  assert.deepEqual(probes, ["uv"]);
  assert.equal(errOut.trim(), formatMissingRuntimeMessage());
});

test("a failed uv install propagates status without falling back to global Python", async (t) => {
  const launch = [];
  const code = await runCli(["version"], {
    env: { EXERGY_LAB_NPM_HOME: isolated(t) },
    probe: (command) => command === "uv",
    spawnSync(command) { launch.push(command); return { status: 42 }; },
  });
  assert.equal(code, 42);
  assert.deepEqual(launch, ["uv"]);
});

test("launcher existence alone does not qualify an earlier Python stack", (t) => {
  const env = { EXERGY_LAB_NPM_HOME: isolated(t) };
  const inventory = [
    "exergy-lab",
    "quantity-quality-mcp",
    "exergy-ledger-mcp",
    "exergy-mcp",
    "information-physics-mcp",
  ];
  const probe = (command, args) => {
    if (command === "uv") return false;
    assert.equal(JSON.parse(args.at(-1))["exergy-lab"], "0.3.4rc2");
    return false;
  };
  const plan = bundledPlan(["version"], env, probe);
  const scripts = joinPath(
    plan.prepareEnv.UV_TOOL_DIR,
    "exergy-lab",
    process.platform === "win32" ? "Scripts" : "bin",
  );
  mkdirSync(scripts, { recursive: true });
  for (const name of inventory) {
    writeFileSync(joinPath(scripts, name + (process.platform === "win32" ? ".exe" : "")), "");
  }
  assert.equal(plan.isReady(), false);
});

test("getUvShellInstallPlan covers Windows PowerShell and POSIX curl/wget fallbacks", () => {
  const winPlan = getUvShellInstallPlan("win32", () => false);
  assert.equal(winPlan.command, "powershell");
  assert.ok(winPlan.args.some((a) => a.includes("https://astral.sh/uv/install.ps1")));

  const curlPlan = getUvShellInstallPlan("darwin", (cmd) => cmd === "curl");
  assert.equal(curlPlan.command, "sh");
  assert.ok(curlPlan.args[1].includes("curl -LsSf https://astral.sh/uv/install.sh"));

  const wgetPlan = getUvShellInstallPlan("linux", (cmd) => cmd === "wget");
  assert.equal(wgetPlan.command, "sh");
  assert.ok(wgetPlan.args[1].includes("wget -qO- https://astral.sh/uv/install.sh"));

  assert.equal(getUvShellInstallPlan("linux", () => false), null);
});

test("buildChildEnv prepends uv directory to PATH without duplicating", () => {
  const fakeBin = path.resolve("fake-uv", "bin", "uv");
  const dir = path.dirname(fakeBin);
  const env1 = buildChildEnv(fakeBin, { PATH: "/usr/bin" });
  assert.equal(env1.PATH, [dir, "/usr/bin"].join(path.delimiter));
  const env2 = buildChildEnv(fakeBin, env1);
  assert.equal(env2.PATH, env1.PATH);
});
