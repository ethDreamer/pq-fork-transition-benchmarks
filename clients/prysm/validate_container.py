#!/usr/bin/env python3
"""Conformance and correctness checks for the Prysm benchmark image.

Runs a built image against extracted released fixtures the way a harness would: read-only
fixture mount, writable results mount, numeric UID/GID, read-only root filesystem and no
network. Checks every result against the fixture manifest and, when `jsonschema` is
installed, against schemas/runner-result-v2.schema.json. Writes an evidence file.

These are correctness and interface checks. The timings they record are not a controlled
performance measurement.

Example:
    python3 clients/prysm/validate_container.py --image pq-transition-bench-prysm \
        --fixtures extracted --results validation --large all
"""

import argparse
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys

LARGE_FIXTURES = [
    "all-self",
    "consolidate",
    "high-fan-in",
    "low-participation",
    "low-participation-seed-1",
    "low-participation-seed-2",
]
POLICIES = ["prepared", "prepared-cache-miss", "cold", "tree-warm"]
STATUSES = {"measured", "not_measured", "not_applicable"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", required=True)
    parser.add_argument("--fixtures", required=True, type=pathlib.Path,
                        help="directory with the extracted correctness/ cases and large fixtures")
    parser.add_argument("--results", required=True, type=pathlib.Path, help="new directory for outputs")
    parser.add_argument("--large", default="none",
                        help="'all', 'none', or a comma-separated list of large fixture ids")
    parser.add_argument("--large-runs", type=int, default=3)
    parser.add_argument("--small-memory", default="2g")
    parser.add_argument("--large-memory", default="12g")
    parser.add_argument("--platform", default=None, help="docker --platform, e.g. linux/amd64")
    parser.add_argument("--emulated", action="store_true", help="record that the image runs under emulation")
    parser.add_argument("--schema", type=pathlib.Path,
                        default=pathlib.Path(__file__).resolve().parents[2] / "schemas" / "runner-result-v2.schema.json")
    args = parser.parse_args()

    out = args.results.resolve()
    out.mkdir(parents=True, exist_ok=False)
    scratch = out / "tampered-fixtures"
    fixtures = args.fixtures.resolve()

    validator = None
    try:
        from jsonschema import Draft202012Validator  # type: ignore

        validator = Draft202012Validator(json.loads(args.schema.read_text()))
    except ImportError:
        print("jsonschema is not installed: structural checks only", file=sys.stderr)

    evidence = {
        "image": args.image,
        "image_id": docker_output(["image", "inspect", args.image, "--format", "{{.Id}}"]),
        "image_architecture": docker_output(["image", "inspect", args.image, "--format", "{{.Os}}/{{.Architecture}}"]),
        "image_labels": json.loads(docker_output(["image", "inspect", args.image, "--format", "{{json .Config.Labels}}"])),
        "docker_server_version": docker_output(["version", "--format", "{{.Server.Version}}"]),
        "docker_operating_system": docker_output(["info", "--format", "{{.OperatingSystem}}"]),
        "host_machine": platform.machine(),
        "host_system": platform.system(),
        "emulated": args.emulated,
        "json_schema_validated": validator is not None,
        "container_flags": "--network none --read-only --cap-drop ALL --security-opt no-new-privileges "
                           "--user <uid>:<gid>; /fixtures read-only bind mount; /results writable bind mount",
        "performance_claim": "None. Timings in this file come from correctness runs.",
        "runs": [],
        "negative_tests": [],
    }

    def docker_run(fixture, name, extra, memory):
        command = ["docker", "run", "--rm", "--network", "none", "--read-only",
                   "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                   "--user", f"{os.getuid()}:{os.getgid()}",
                   "--memory", memory, "--memory-swap", memory]
        if args.platform:
            command += ["--platform", args.platform]
        command += ["--mount", f"type=bind,src={fixture},dst=/fixtures,readonly",
                    "--mount", f"type=bind,src={out},dst=/results",
                    args.image, *extra]
        result = subprocess.run(command, capture_output=True, text=True)
        (out / f"{name}.log").write_text(result.stdout + result.stderr)
        return result

    def run_args(name, runs, policy, extra=()):
        return ["run", "--fixture", "/fixtures", "--runs", str(runs), "--cache-policy", policy,
                "--output", f"/results/{name}.json", *extra]

    def expect_success(fixture, name, runs, policy, memory, extra=(), need_reference=False):
        output = out / f"{name}.json"
        assert not output.exists(), name
        result = docker_run(fixture, name, run_args(name, runs, policy, extra), memory)
        assert result.returncode == 0, f"{name}: exit {result.returncode}\n{result.stderr}"
        data = json.loads(output.read_text())
        if validator is not None:
            validator.validate(data)
        manifest = json.loads((fixture / "manifest.json").read_text())
        assert data["manifest"] == manifest, f"{name}: result manifest differs from the fixture manifest"
        assert data["interface_version"] == 2 and data["cache_policy"] == policy, name
        assert data["build"]["implementation_revision"], name
        for category in ("preprocessing", "pre_upgrade"):
            accounting = data[category]
            assert accounting["status"] in STATUSES, (name, category)
            assert accounting["scope"] and accounting["notes"], (name, category)
            if accounting["status"] == "measured":
                assert isinstance(accounting["duration_ms"], (int, float)) and accounting["duration_ms"] >= 0
            else:
                assert accounting["duration_ms"] is None, (name, category)
        rows = data["results"]
        assert len(rows) == runs, f"{name}: {len(rows)} rows for {runs} runs"
        for i, row in enumerate(rows):
            assert row["iteration"] == i, name
            assert row["run_kind"] == ("first-in-process" if i == 0 else "repeated-in-process"), name
            assert isinstance(row["upgrade_ms"], (int, float)) and row["upgrade_ms"] >= 0, name
            assert row["post_root"] == manifest["expected_post_root"], f"{name}: post root mismatch"
            if need_reference:
                assert row["post_ssz_matches_reference"] is True, f"{name}: post SSZ not compared"
        assert output.stat().st_uid == os.getuid(), f"{name}: result is not owned by the invoking user"
        if policy == "prepared":
            assert data["preprocessing"]["status"] == "measured", name
            assert all(r["prepared_cache"]["validator_legacy_key_cache_missing"] == 0
                       and r["prepared_cache"]["validator_legacy_key_cache_stale"] == 0 for r in rows), name
        if policy == "prepared-cache-miss":
            assert all(r["prepared_cache"]["validator_legacy_key_cache_missing"] > 0 for r in rows), name
        record = {
            "fixture": fixture.name, "policy": policy, "runs": runs, "all_roots_match": True,
            "post_root": rows[0]["post_root"],
            "post_ssz_matches_reference": True if need_reference else None,
            "upgrade_ms": [round(r["upgrade_ms"], 3) for r in rows],
            "preprocessing_status": data["preprocessing"]["status"],
            "preprocessing_ms": data["preprocessing"]["duration_ms"],
            "pre_upgrade_status": data["pre_upgrade"]["status"],
            "peak_process_rss_bytes": rows[-1]["peak_process_rss_bytes"],
            "gomaxprocs": data["concurrency"]["gomaxprocs"],
        }
        evidence["runs"].append(record)
        print(f"PASS {name}", flush=True)
        return data

    def expect_failure(fixture, name, extra, description, code=None):
        before = {p.name for p in out.iterdir()}
        result = docker_run(fixture, name, extra, args.small_memory)
        assert result.returncode != 0, f"{name}: unexpectedly succeeded"
        if code is not None:
            assert result.returncode == code, f"{name}: exit {result.returncode}, expected {code}"
        assert result.stderr.strip(), f"{name}: no diagnostic on stderr"
        new = {p.name for p in out.iterdir()} - before - {f"{name}.log"}
        assert not new, f"{name}: failed run left {new}"
        evidence["negative_tests"].append({"test": description, "exit_code": result.returncode, "result_file_left": False})
        print(f"PASS {name} (rejected, exit {result.returncode})", flush=True)

    # Help, supported policies and build provenance.
    help_result = docker_run(fixtures, "help", ["--help"], args.small_memory)
    assert help_result.returncode == 0 and "cache-policy" in help_result.stdout
    policies = json.loads(docker_run(fixtures, "policies", ["policies"], args.small_memory).stdout)
    assert [p["name"] for p in policies] == POLICIES, policies
    evidence["advertised_policies"] = [p["name"] for p in policies]
    evidence["build"] = json.loads(docker_run(fixtures, "version", ["version"], args.small_memory).stdout)
    assert evidence["image_labels"]["org.ethereum.pq-benchmark.interface.version"] == "2"

    # All released correctness cases, every policy, with full post-state SSZ comparison.
    cases = sorted(p for p in (fixtures / "correctness").iterdir() if p.is_dir())
    assert len(cases) == 11, f"expected 11 correctness cases, found {len(cases)}"
    for case in cases:
        for policy in POLICIES:
            extra = ("--cache-miss-tail", "2", "--cache-miss-corrupt", "3") if policy == "prepared-cache-miss" else ()
            expect_success(case, f"correctness-{case.name}-{policy}", 3, policy, args.small_memory, extra, need_reference=True)
    expect_success(cases[0], "correctness-single-run", 1, "prepared", args.small_memory, need_reference=True)
    expect_success(cases[0], "correctness-ten-runs", 10, "prepared", args.small_memory, need_reference=True)

    # Failure behaviour.
    base = cases[0]

    def tampered(kind):
        target = scratch / kind
        shutil.copytree(base, target)
        return target

    wrong_root = tampered("wrong-expected-root")
    manifest = json.loads((wrong_root / "manifest.json").read_text())
    manifest["expected_post_root"] = "0x" + "00" * 32
    (wrong_root / "manifest.json").write_text(json.dumps(manifest))
    corrupt = tampered("corrupt-input")
    state = bytearray((corrupt / "state.ssz").read_bytes())
    state[-1] ^= 1
    (corrupt / "state.ssz").write_bytes(state)
    truncated = tampered("truncated-input")
    (truncated / "state.ssz").write_bytes((truncated / "state.ssz").read_bytes()[:100000])
    rechecksummed = tampered("corrupt-input-with-matching-checksum")
    state = bytearray((rechecksummed / "state.ssz").read_bytes())
    state[100] ^= 1
    (rechecksummed / "state.ssz").write_bytes(state)
    import hashlib

    manifest = json.loads((rechecksummed / "manifest.json").read_text())
    manifest["pre_state_sha256"] = hashlib.sha256(state).hexdigest()
    (rechecksummed / "manifest.json").write_text(json.dumps(manifest))
    other_spec = tampered("unsupported-spec")
    manifest = json.loads((other_spec / "manifest.json").read_text())
    manifest["spec_sha"] = "a" * 40
    (other_spec / "manifest.json").write_text(json.dumps(manifest))

    for policy in ("prepared", "cold"):
        expect_failure(wrong_root, f"neg-wrong-root-{policy}", run_args(f"neg-wrong-root-{policy}", 2, policy),
                       f"incorrect expected_post_root rejected ({policy})", 1)
        expect_failure(corrupt, f"neg-corrupt-{policy}", run_args(f"neg-corrupt-{policy}", 2, policy),
                       f"input checksum corruption rejected ({policy})", 1)
        expect_failure(rechecksummed, f"neg-rechecksummed-{policy}", run_args(f"neg-rechecksummed-{policy}", 2, policy),
                       f"corrupt input with a recomputed checksum rejected by root checks ({policy})", 1)
    expect_failure(truncated, "neg-truncated", run_args("neg-truncated", 1, "prepared"), "truncated input rejected", 1)
    expect_failure(other_spec, "neg-spec", run_args("neg-spec", 1, "prepared"), "unsupported spec_sha rejected", 1)
    expect_failure(base, "neg-policy", run_args("neg-policy", 1, "warm"), "unsupported cache policy rejected", 2)
    expect_failure(base, "neg-runs-zero", run_args("neg-runs-zero", 0, "prepared"), "--runs 0 rejected", 2)
    expect_failure(base, "neg-runs-negative", run_args("neg-runs-negative", -3, "prepared"), "negative --runs rejected", 2)
    expect_failure(base, "neg-runs-text", run_args("neg-runs-text", "x", "prepared"), "non-numeric --runs rejected", 2)
    expect_failure(base, "neg-unknown-flag", run_args("neg-unknown-flag", 1, "prepared", ("--fast",)), "unknown flag rejected", 2)
    expect_failure(base, "neg-no-output", ["run", "--fixture", "/fixtures", "--runs", "1", "--cache-policy", "prepared"],
                   "missing --output rejected", 2)
    expect_failure(base, "neg-existing-output",
                   ["run", "--fixture", "/fixtures", "--runs", "1", "--cache-policy", "prepared",
                    "--output", "/results/correctness-single-run.json"],
                   "existing output file not replaced", 1)
    shutil.rmtree(scratch)

    # Mainnet-sized fixtures: expected roots under the primary policy, and each secondary
    # policy once on the first selected fixture.
    large = []
    if args.large == "all":
        large = LARGE_FIXTURES
    elif args.large != "none":
        large = [name.strip() for name in args.large.split(",") if name.strip()]
    for index, name in enumerate(large):
        fixture = fixtures / name
        assert (fixture / "state.ssz").is_file(), f"large fixture {name} is not extracted"
        expect_success(fixture, f"large-{name}-prepared", args.large_runs, "prepared", args.large_memory)
        if index == 0:
            for policy in ("prepared-cache-miss", "cold", "tree-warm"):
                expect_success(fixture, f"large-{name}-{policy}", 2, policy, args.large_memory)
    evidence["large_fixtures_checked"] = list(large)
    evidence["correctness_cases_checked"] = [c.name for c in cases]
    evidence["memory_limits"] = {"correctness": args.small_memory, "large": args.large_memory}

    (out / "validation-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(f"All checks passed. Evidence: {out / 'validation-evidence.json'}")


def docker_output(arguments):
    return subprocess.run(["docker", *arguments], check=True, capture_output=True, text=True).stdout.strip()


if __name__ == "__main__":
    main()
