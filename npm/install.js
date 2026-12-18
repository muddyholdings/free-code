#!/usr/bin/env node
"use strict";

const { spawnSync } = require("child_process");
const path = require("path");
const { version } = require("./package.json");
const envDir = path.join(__dirname, ".venv");
const windows = process.platform === "win32";
const candidates = windows ? [["py", "-3"], ["python"], ["python3"]] : [["python3"], ["python"]];
const python = candidates.find(([cmd, ...args]) =>
  spawnSync(cmd, [...args, "-I", "-c", "import sys, venv; sys.exit(sys.version_info < (3, 9))"]).status === 0
);
if (!python) {
  console.error("free-code requires Python 3.9+ with venv support. See https://free.ai/code/cli/");
  process.exit(1);
}

function run(cmd, args) {
  const result = spawnSync(cmd, args, { stdio: "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status || 1);
}

// A global npm executable can occupy the same PATH entry as a pip script.
run(python[0], [...python.slice(1), "-I", "-m", "venv", envDir]);
const interpreter = path.join(envDir, windows ? "Scripts/python.exe" : "bin/python");
run(interpreter, ["-I", "-m", "pip", "install", "freeai-code==" + version]);
