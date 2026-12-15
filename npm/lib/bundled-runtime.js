"use strict";

const { createHash } = require("node:crypto");
const { existsSync, readFileSync } = require("node:fs");
const { homedir } = require("node:os");
const path = require("node:path");
const { exergyLabPythonVersion } = require("../package.json");

const wheelhouse = path.resolve(__dirname, "../wheels");
const packages = {
  "exergy-lab": [exergyLabPythonVersion, "exergy-lab"],
  "quantity-and-quality": ["0.14.4rc1", "quantity-quality-mcp"],
  "exergy-ledger": ["0.4.5rc1", "exergy-ledger-mcp"],
  "exergy-imperative": ["0.11.2rc1", "exergy-mcp"],
  "information-physics": ["0.2.3rc2", "information-physics-mcp"],
};
const probeCode = [
  "import sys, importlib.metadata as m, json",
  "pins = json.loads(sys.argv[1])",
  "sys.exit(not (sys.version_info[:2] == (3, 11)",
  " and all(m.version(name) == pin for name, pin in pins.items())))",
].join("\n");

function bundledPlan(forwarded, env, check, platform = process.platform, homeDir = homedir()) {
  const windows = platform === "win32";
  const userData = windows
    ? env.LOCALAPPDATA || path.join(homeDir, "AppData", "Local")
    : env.XDG_DATA_HOME || path.join(homeDir, ".local", "share");
  const base = path.resolve(
    env.EXERGY_LAB_NPM_HOME || path.join(userData, "exergy-lab", "npm-runtime"),
    exergyLabPythonVersion,
  );
  const toolDir = path.join(base, "tools");
  const scripts = path.join(toolDir, "exergy-lab", windows ? "Scripts" : "bin");
  const commandPath = (name) => path.join(scripts, windows ? `${name}.exe` : name);
  const commands = Object.values(packages).map(([, name]) => commandPath(name));
  const pins = Object.fromEntries(Object.entries(packages).map(([name, [pin]]) => [name, pin]));
  const isReady = () => commands.every((command) => existsSync(command)) &&
    check(commandPath(windows ? "python" : "python3"), [
      "-I", "-c", probeCode, JSON.stringify(pins),
    ]);
  return {
    command: commands[0],
    args: forwarded,
    isReady,
    prepareEnv: { UV_TOOL_DIR: toolDir, UV_TOOL_BIN_DIR: path.join(base, "bin") },
  };
}

function buildInstallArgs(directory = wheelhouse) {
  const { files } = JSON.parse(readFileSync(path.join(directory, "manifest.json"), "utf8"));
  const expected = Object.entries(packages).map(([name, [pin]]) =>
    `${name.replaceAll("-", "_")}-${pin}-py3-none-any.whl`);
  if (Object.keys(files).length !== expected.length) throw new Error("Expected five bundled RC2 wheels");
  const wheels = expected.map((name) => {
    const wheel = path.join(directory, name);
    if (!Object.hasOwn(files, name) ||
        createHash("sha256").update(readFileSync(wheel)).digest("hex") !== files[name]) {
      throw new Error(`Bundled wheel checksum failed: ${name}`);
    }
    return wheel;
  });
  const [installer, ...tools] = wheels;
  return [
    "tool", "install", "--python", "3.11", "--link-mode", "copy", "--force",
    ...tools.flatMap((name) => ["--with", name]),
    installer,
  ];
}

module.exports = { bundledPlan, buildInstallArgs, packages };
