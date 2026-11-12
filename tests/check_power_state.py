#!/usr/bin/env python3
# Copyright (c) 2026 amgskobo
# SPDX-License-Identifier: MIT
"""Require one power observation per poll and reject the unchanged prior source."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ASSERTION = "poll must use one encoded power-state observation"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.parent.resolve() / args.output.name
    output.mkdir(parents=True, exist_ok=False)
    baseline = args.baseline_source.resolve(strict=True)
    if baseline.name != "display_72x40_power.c":
        parser.error("baseline source must be named display_72x40_power.c")
    spec = importlib.util.spec_from_file_location("display_runtime", ROOT / "tests/runtime/run.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    fixture = next(item for item in runner.fixtures if item[0] == "power")
    commands = []
    sources = {}

    def run(command):
        result = subprocess.run(command, capture_output=True, text=True)
        commands.append({"command": [str(item) for item in command],
                         "exit": result.returncode,
                         "stdout": result.stdout, "stderr": result.stderr})
        (output / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        return result

    for label, source in (("baseline", baseline),
                          ("current", ROOT / "src/display_72x40_power.c")):
        runner.source_dir = source.parent
        rendered, _ranges = runner.render_fixture(fixture)
        unit = output / (label + ".c")
        unit.write_text(rendered)
        binary = output / label
        run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
             "-I" + str(ROOT / "include"), str(unit), "-o", str(binary)]).check_returncode()
        result = run([str(binary)])
        if label == "baseline":
            if result.returncode == 0 or ASSERTION not in result.stderr:
                raise RuntimeError("prior source did not fail the single-observation assertion")
        else:
            result.check_returncode()
            if "display power reporter: PASS" not in result.stdout:
                raise RuntimeError("current reporter did not complete its behavioral fixture")
        sources[label] = {"source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                          "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                          "exit": result.returncode}
    sources["harness_sha256"] = hashlib.sha256(
        (ROOT / "tests/runtime/power_harness.c").read_bytes()).hexdigest()
    (output / "summary.json").write_text(json.dumps(sources, indent=2) + "\n")
    print("power state: current PASS; unchanged prior source rejected at the single-observation assertion")


if __name__ == "__main__":
    main()
