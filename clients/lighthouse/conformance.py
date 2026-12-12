#!/usr/bin/env python3
"""Interface-v3 conformance suite for the Lighthouse adapter on v0.3.1 small cases.

Runs every small correctness case with the full variant and, where a key-only oracle exists,
the key-only variant, under the supported cache policies with repeated rows; runs the
untimed differential `verify-preparation` (complete SSZ against shipped reference states);
and checks failure behaviour (old after-epoch fixtures, corrupted input, wrong oracles,
invalid variant/fixture combinations, bad configuration and invalid arguments), requiring a
non-zero exit and no result file.

Use either --binary PATH or --image IMAGE (run under docker with no network, a read-only
root filesystem, the caller's numeric UID/GID and read-only fixture mounts).
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from validate_result import validate  # noqa: E402

EXPECTED_CASES = 15


class Runner:
    def __init__(self, args):
        self.binary, self.image, self.platform = args.binary, args.image, args.platform
        self.out = args.out

    def command(self, fixture, argv):
        if self.binary:
            return [str(self.binary)] + [a.replace("{F}", str(fixture)).replace("{O}", str(self.out)) for a in argv]
        docker = ["docker", "run", "--rm", "--network", "none", "--read-only",
                  "--user", f"{os.getuid()}:{os.getgid()}", "--memory", "4g", "--memory-swap", "4g",
                  "--mount", f"type=bind,src={fixture},dst=/fixtures,readonly",
                  "--mount", f"type=bind,src={self.out},dst=/results"]
        if self.platform:
            docker += ["--platform", self.platform]
        return docker + [self.image] + [a.replace("{F}", "/fixtures").replace("{O}", "/results") for a in argv]

    def invoke(self, fixture, name, argv):
        result = subprocess.run(self.command(fixture, argv), capture_output=True, text=True)
        (self.out / f"{name}.log").write_text(result.stdout + result.stderr)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--binary", type=pathlib.Path)
    group.add_argument("--image")
    parser.add_argument("--platform")
    parser.add_argument("--correctness", type=pathlib.Path, required=True, help="extracted v0.3.1 correctness/ directory")
    parser.add_argument("--old-fixture", type=pathlib.Path, required=True, help="an after-epoch v0.1.0/v0.2 fixture directory")
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()
    # Docker bind mounts require absolute paths.
    args.out = args.out.resolve()
    args.correctness = args.correctness.resolve()
    args.old_fixture = args.old_fixture.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    runner = Runner(args)
    passed, failures = [], []

    def run_case(fixture, name, variant, policy, runs):
        output = args.out / f"{name}.json"
        argv = ["run", "--fixture", "{F}", "--variant", variant, "--cache-policy", policy,
                "--runs", str(runs), "--output", f"{{O}}/{name}.json"]
        result = runner.invoke(fixture, name, argv)
        try:
            assert result.returncode == 0, result.stderr.strip().splitlines()[-1:]
            validate(output, fixture, variant, policy, runs)
            assert output.stat().st_uid == os.getuid(), "result not owned by caller"
            passed.append(name)
        except Exception as error:  # noqa: BLE001
            failures.append(f"{name}: {error}")

    def verify_case(fixture, name, variant):
        argv = ["verify-preparation", "--fixture", "{F}", "--variant", variant, "--output", f"{{O}}/{name}.json"]
        result = runner.invoke(fixture, name, argv)
        try:
            assert result.returncode == 0, result.stderr.strip().splitlines()[-1:]
            report = json.loads((args.out / f"{name}.json").read_text())
            checks = report["checks"]
            assert checks[0]["reference_ssz"]["available"] and checks[0]["reference_ssz"]["post_ssz_equal"], "reference SSZ"
            assert all(c.get("post_ssz_equal", True) and c.get("pre_upgrade_ssz_equal", True) for c in checks)
            assert len(checks) == 7, f"expected 7 differential checks, found {len(checks)}"
            passed.append(name)
        except Exception as error:  # noqa: BLE001
            failures.append(f"{name}: {error}")

    def expect_failure(fixture, name, argv, needle):
        output = args.out / f"{name}.json"
        argv = [a.replace("{NAME}", name) for a in argv]
        result = runner.invoke(fixture, name, argv)
        text = result.stdout + result.stderr
        try:
            assert result.returncode != 0, "unexpectedly succeeded"
            assert not output.exists() and not output.with_suffix(".partial").exists(), "left a result file"
            assert needle.lower() in text.lower(), f"missing message {needle!r}: {text.strip()[-300:]}"
            passed.append(name)
        except Exception as error:  # noqa: BLE001
            failures.append(f"{name}: {error}")

    help_result = runner.invoke(args.correctness, "help", ["--help"])
    if help_result.returncode != 0 or "interface v3" not in help_result.stdout:
        failures.append("help output")
    else:
        passed.append("help")

    cases = sorted(p for p in args.correctness.iterdir() if p.is_dir())
    if len(cases) != EXPECTED_CASES:
        failures.append(f"expected {EXPECTED_CASES} small cases, found {len(cases)}")
    key_only_cases = [c for c in cases if (c / "manifest-key-only.json").exists()]
    for fixture in cases:
        run_case(fixture, f"{fixture.name}-full-prepared", "full", "prepared", 2)
        run_case(fixture, f"{fixture.name}-full-cold", "full", "cold", 1)
        verify_case(fixture, f"{fixture.name}-full-verify", "full")
    for fixture in key_only_cases:
        run_case(fixture, f"{fixture.name}-key-only-prepared", "key-only", "prepared", 2)
        run_case(fixture, f"{fixture.name}-key-only-cold", "key-only", "cold", 1)
        verify_case(fixture, f"{fixture.name}-key-only-verify", "key-only")
    first = args.correctness / "all-self"
    run_case(first, "all-self-full-tree-warm", "full", "tree-warm", 2)
    run_case(first, "all-self-key-only-tree-warm", "key-only", "tree-warm", 2)

    base = ["run", "--fixture", "{F}", "--runs", "1", "--output", "{O}/{NAME}.json"]
    prepared_full = base + ["--cache-policy", "prepared", "--variant", "full"]
    prepared_key_only = base + ["--cache-policy", "prepared", "--variant", "key-only"]
    expect_failure(args.old_fixture, "reject-old-after-epoch-fixture", prepared_full, "format")
    no_key_only = next(c for c in cases if not (c / "manifest-key-only.json").exists())
    expect_failure(no_key_only, "reject-key-only-without-oracle", prepared_key_only, "key-only")
    expect_failure(first, "reject-zero-runs", base[:4] + ["0"] + base[5:] + ["--cache-policy", "cold", "--variant", "full"], "positive")
    expect_failure(first, "reject-prefix-without-prepared", base + ["--cache-policy", "cold", "--variant", "full", "--preparation-prefix", "0"], "requires")
    expect_failure(first, "reject-prefix-out-of-range", prepared_full + ["--preparation-prefix", "999999999"], "prefix")
    expect_failure(first, "reject-missing-variant", base + ["--cache-policy", "prepared"], "--variant")
    expect_failure(first, "reject-unknown-policy", base + ["--cache-policy", "warmest", "--variant", "full"], "invalid value")
    expect_failure(first, "reject-unsupported-diagnostic", ["diagnose-registration-stage", "--fixture", "{F}", "--runs", "1",
                   "--cache-policy", "prepared", "--output", "{O}/{NAME}.json"], "unrecognized subcommand")

    scratch = args.out / "mutated"

    def mutated(name, edit):
        target = scratch / name
        shutil.copytree(first, target)
        edit(target)
        return target

    def edit_json(path, change):
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data))

    def flip_last_byte(path):
        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)

    zero = "0x" + "00" * 32
    mutations = [
        ("reject-corrupt-input", lambda d: flip_last_byte(d / "state.ssz"), prepared_full, "checksum"),
        ("reject-wrong-intermediate-root", lambda d: edit_json(d / "manifest.json", lambda m: m.update(expected_pre_upgrade_root=zero)), prepared_full, "intermediate"),
        ("reject-wrong-final-root", lambda d: edit_json(d / "manifest.json", lambda m: m.update(expected_post_root=zero)), prepared_full, "final post-upgrade root"),
        ("reject-wrong-key-only-final-root", lambda d: edit_json(d / "manifest-key-only.json", lambda m: m.update(expected_post_root=zero)), prepared_key_only, "final post-upgrade root"),
        ("reject-wrong-input-root", lambda d: edit_json(d / "manifest.json", lambda m: m.update(pre_state_root=zero)), prepared_full, "input root"),
        ("reject-wrong-boundary", lambda d: edit_json(d / "manifest.json", lambda m: m.update(boundary_id="after_heze_epoch_processing")), prepared_full, "boundary"),
        ("reject-wrong-slot", lambda d: edit_json(d / "manifest.json", lambda m: m.update(state_slot=m["state_slot"] + 1)), prepared_full, "slot"),
        ("reject-diagnostic-checkpoint", lambda d: edit_json(d / "manifest.json", lambda m: m.update(artifact_role="secondary_registration_stage_checkpoint")), prepared_full, "diagnostic"),
        ("reject-wrong-spec", lambda d: edit_json(d / "manifest.json", lambda m: m.update(spec_sha="0" * 40)), prepared_full, "spec"),
        ("reject-config-mismatch", lambda d: edit_json(d / "config.json", lambda c: c.update(CORE_SIZE=1)), prepared_full, "config"),
        ("reject-key-only-input-mismatch", lambda d: edit_json(d / "manifest-key-only.json", lambda m: m.update(expected_pre_upgrade_root=zero)), prepared_key_only, "identity"),
        ("reject-key-only-wrong-definition", lambda d: edit_json(d / "manifest-key-only.json", lambda m: m["experiment"].update(variant_definition="orbit-key-only-v2")), prepared_key_only, "orbit-key-only-v1"),
        ("reject-full-with-key-only-oracle", lambda d: shutil.copy(d / "manifest-key-only.json", d / "manifest.json"), prepared_full, "full"),
    ]
    for name, edit, argv, needle in mutations:
        expect_failure(mutated(name, edit), name, argv, needle)

    # A consolidation-bearing input must be rejected by C even if a key-only manifest is supplied.
    consolidation = args.correctness / "consolidations"
    target = scratch / "reject-key-only-consolidation-input"
    shutil.copytree(consolidation, target)
    full = json.loads((target / "manifest.json").read_text())
    fake = json.loads((first / "manifest-key-only.json").read_text())
    for key in ("pre_state_sha256", "pre_state_bytes", "pre_state_root", "expected_pre_upgrade_root", "expected_post_root"):
        fake[key] = full[key]
    (target / "manifest-key-only.json").write_text(json.dumps(fake))
    expect_failure(target, "reject-key-only-consolidation-input", prepared_key_only, "consolidation registrations")

    occupied = args.out / "occupied.json"
    occupied.write_text("{}")
    result = runner.invoke(first, "reject-existing-output", ["run", "--fixture", "{F}", "--runs", "1", "--cache-policy", "cold", "--variant", "full", "--output", "{O}/occupied.json"])
    if result.returncode != 0 and occupied.read_text() == "{}":
        passed.append("reject-existing-output")
    else:
        failures.append("reject-existing-output")

    shutil.rmtree(scratch, ignore_errors=True)
    summary = {"passed": len(passed), "failed": failures, "cases": [c.name for c in cases],
               "key_only_cases": [c.name for c in key_only_cases], "checks": passed}
    (args.out / "conformance-summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({"passed": len(passed), "failed": failures}, indent=2))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
