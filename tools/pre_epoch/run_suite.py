#!/usr/bin/env python3
"""Reproduce all release inputs/oracles. Correctness work may run concurrently."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

SCENARIOS = ["all-self", "matrix-heavy-A", "matrix-heavy-B", "matrix-moderate-A", "matrix-moderate-B", "high-fan-in", "low-participation", "low-participation-seed-1", "low-participation-seed-2"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--scenarios", nargs="+", choices=SCENARIOS, default=SCENARIOS)
    parser.add_argument("--resume", action="store_true", help="reuse completed verified outputs (requires identical tooling/pins)")
    args = parser.parse_args()
    assert 1 <= args.jobs <= 3
    script = Path(__file__).with_name("suite.py")
    logs = args.work / "logs"; logs.mkdir(parents=True, exist_ok=True)
    def run(label, command):
        print("START", label, flush=True)
        with (logs / (label + ".log")).open("w") as stream:
            subprocess.run([sys.executable, str(script), *map(str, command)], stdout=stream, stderr=subprocess.STDOUT, check=True)
        print("PASS", label, flush=True)
    if not args.resume:
        run("small", ["small", "--template", args.template, "--output", args.work / "correctness"])
        run("staging", ["prepare-source", "--source", args.source, "--template", args.template, "--output", args.work / "staging"])
    def scenario(name):
        folder = args.work / "fixtures" / name
        if args.resume and (folder / "reference-verification.json").exists() and (args.work / "diagnostics" / name / "manifest.json").exists():
            print("REUSE", name, flush=True); return
        old_manifest = folder / "manifest.json"
        old_hash = json.loads(old_manifest.read_text())["pre_state_sha256"] if old_manifest.exists() else None
        run(name + "-generate", ["generate", "--staging", args.work / "staging/staging.ssz", "--template", args.template, "--scenario", name, "--output", folder])
        if old_hash is not None:
            assert json.loads(old_manifest.read_text())["pre_state_sha256"] == old_hash, name + " regenerated input changed"
        run(name + "-verify", ["verify", "--fixture", folder, "--output", args.work / "diagnostics" / name])
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(scenario, args.scenarios))
    print("ALL INPUTS AND ORACLES VERIFIED", flush=True)

if __name__ == "__main__":
    main()
