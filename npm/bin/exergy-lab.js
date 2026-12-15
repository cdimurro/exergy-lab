#!/usr/bin/env node
"use strict";

const { runCli } = require("../lib/launcher");

runCli(process.argv.slice(2))
  .then((exitCode) => {
    process.exit(exitCode);
  })
  .catch((error) => {
    process.stderr.write(`Unexpected Exergy Lab launcher failure: ${error && error.message ? error.message : String(error)}\n`);
    process.exit(1);
  });
