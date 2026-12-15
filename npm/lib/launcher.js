"use strict";

const { spawnSync } = require("node:child_process");
const path = require("node:path");
const { bundledPlan, buildInstallArgs } = require("./bundled-runtime");
const {
  findInstalledUv,
  getKnownUvCandidates,
  getUvShellInstallPlan,
  installUvViaNodeFetch,
} = require("./uv-bootstrap");

function defaultProbe(command, args) {
  const res = spawnSync(command, args, {
    stdio: "ignore",
    windowsHide: true,
  });
  return !res.error && res.status === 0;
}

/**
 * Default bare invocation and flag-first invocations (except -h/--help) to `setup`.
 */
function normalizeArgs(cliArgs) {
  const raw = Array.isArray(cliArgs) ? cliArgs.slice() : [];
  if (raw.length === 0 || (raw[0].startsWith("-") && raw[0] !== "-h" && raw[0] !== "--help")) {
    return ["setup", ...raw];
  }
  return raw;
}

function buildChildEnv(command, baseEnv) {
  const env = Object.assign({}, baseEnv || process.env);
  if (command && path.isAbsolute(command)) {
    const binDir = path.dirname(command);
    const pathKey = Object.keys(env).find((k) => k.toLowerCase() === "path") || "PATH";
    const current = env[pathKey] || "";
    const parts = current.split(path.delimiter).filter(Boolean);
    if (!parts.includes(binDir)) {
      env[pathKey] = [binDir, ...parts].join(path.delimiter);
    }
  }
  return env;
}

function formatMissingRuntimeMessage() {
  return [
    "Could not find or automatically install `uv` to set up the bundled Exergy Lab runtime.",
    "",
    "Manual setup (isolated, no global Python changes):",
    "  1. Install uv: https://docs.astral.sh/uv/getting-started/installation/",
    "  2. Re-run:     npx -y exergy-lab",
    "",
    "Docs: https://github.com/cdimurro/exergy-lab",
  ].join("\n");
}

async function installUvAutomatically(options = {}) {
  const runner = options.spawnSync || spawnSync;
  const stderr = options.stderr || process.stderr;
  const platform = options.platform || process.platform;
  const env = options.env || process.env;
  const check = typeof options.probe === "function" ? options.probe : defaultProbe;

  stderr.write("uv not found — installing uv automatically so bundled Exergy Lab can run...\n");

  if (platform !== "win32") {
    const nodeInstallDir = await installUvViaNodeFetch(options);
    if (nodeInstallDir) {
      const found = findInstalledUv({ ...options, probe: check });
      if (found) return found;
    }
  }

  const shellPlan = getUvShellInstallPlan(platform, check);
  if (!shellPlan) {
    return null;
  }

  const res = runner(shellPlan.command, shellPlan.args, {
    stdio: "inherit",
    windowsHide: false,
    env,
  });
  if (res.error || res.status !== 0) {
    return null;
  }

  return findInstalledUv({ ...options, probe: check });
}

async function runCli(cliArgs, options = {}) {
  const runner = options.spawnSync || spawnSync;
  const stderr = options.stderr || process.stderr;
  const env = options.env || process.env;
  const check = typeof options.probe === "function" ? options.probe : defaultProbe;
  const autoInstallDisabled =
    options.autoInstall === false ||
    env.EXERGY_LAB_NO_AUTO_INSTALL === "1" ||
    env.EXERGY_LAB_NO_AUTO_INSTALL === "true";

  const forwarded = normalizeArgs(cliArgs);
  const plan = bundledPlan(forwarded, env, check, options.platform, options.homeDir);
  let uvCmd = findInstalledUv({ ...options, probe: check });

  if (!plan.isReady()) {
    if (!uvCmd && !autoInstallDisabled) {
      uvCmd = await installUvAutomatically({ ...options, probe: check });
    }
    if (!uvCmd) {
      stderr.write(formatMissingRuntimeMessage() + "\n");
      return 1;
    }

    try {
      const installEnv = { ...buildChildEnv(uvCmd, env), ...plan.prepareEnv };
      const installArgs = buildInstallArgs(options.wheelhouse);
      const result = runner(uvCmd, installArgs, {
        stdio: "inherit",
        windowsHide: false,
        env: installEnv,
      });
      if (result.error) throw result.error;
      if (result.status !== 0) return typeof result.status === "number" ? result.status : 1;
      if (!plan.isReady()) {
        throw new Error("The installed tool environment does not match the bundled RC2 versions");
      }
    } catch (error) {
      stderr.write(`Failed to install bundled Exergy Lab: ${error.message}\n`);
      return 1;
    }
  }

  const res = runner(plan.command, plan.args, {
    stdio: "inherit",
    windowsHide: false,
    env: buildChildEnv(uvCmd, env),
  });
  if (res.error) {
    stderr.write(`Failed to launch Exergy Lab: ${res.error.message}\n`);
    return 1;
  }
  return typeof res.status === "number" ? res.status : 1;
}

module.exports = {
  buildChildEnv,
  findInstalledUv,
  formatMissingRuntimeMessage,
  getKnownUvCandidates,
  installUvAutomatically,
  normalizeArgs,
  runCli,
};
