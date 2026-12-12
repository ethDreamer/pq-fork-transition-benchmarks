#!/usr/bin/env python3
"""Conformance and correctness checks for the Prysm benchmark image, container interface v3.

Runs a built image against the extracted v0.3.1 fixtures the way a harness would: read-only
fixture mount, writable results mount, numeric UID/GID, read-only root filesystem and no
network. Checks every result against the selected fixture manifest (manifest.json for the
full upgrade, manifest-key-only.json for the key-only upgrade) and, when `jsonschema` is
installed, against schemas/runner-result-v3.schema.json. Writes an evidence file.

These are correctness and interface checks. The timings they record are not a controlled
performance measurement.

Example:
    python3 clients/prysm/validate_container.py --image pq-transition-bench-prysm \
        --fixtures extracted --results validation --large all
"""

import argparse
import hashlib
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys

BENCHMARK_ID = "pq-orbit-pr5989-b9bcbcc-pre-epoch"
MEASUREMENT_PROTOCOL = "v0.3.0"
# Large inputs and the upgrade variants each supports (arm in the A/B/C contract).
LARGE_FIXTURES = {
    "all-self": {"full": "B", "key-only": "C"},
    "matrix-moderate-A": {"full": "A"},
    "matrix-moderate-B": {"full": "B", "key-only": "C"},
    "matrix-heavy-A": {"full": "A"},
    "matrix-heavy-B": {"full": "B", "key-only": "C"},
    "high-fan-in": {"full": None},
    "low-participation": {"full": None},
    "low-participation-seed-1": {"full": None},
    "low-participation-seed-2": {"full": None},
}
KEY_ONLY_CASES = {
    "all-self", "builder-payment-quorum", "deposit-postpone-withdrawn-unfinalized",
    "ejection-activation-slashing", "new-validator-and-topup", "ordinary-pending-consolidation",
    "slashed-and-exited", "threshold-edges",
}
POLICIES = ["prepared", "prepared-cache-miss", "cold", "tree-warm"]
VARIANTS = ["full", "key-only"]
MANIFEST = {"full": "manifest.json", "key-only": "manifest-key-only.json"}
IMPLEMENTATION_VARIANT = {"full": "full", "key-only": "key_only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", required=True)
    parser.add_argument("--fixtures", required=True, type=pathlib.Path,
                        help="directory holding the extracted correctness/ cases")
    parser.add_argument("--large-dir", type=pathlib.Path, default=None,
                        help="directory holding the extracted large fixtures (default: --fixtures)")
    parser.add_argument("--diagnostics-dir", type=pathlib.Path, default=None,
                        help="extracted diagnostics/ checkpoints; if given, primary `run` must reject them")
    parser.add_argument("--old-fixture", type=pathlib.Path, default=None,
                        help="an extracted v0.1.0 (after-epoch, format 1) fixture that must be rejected")
    parser.add_argument("--results", required=True, type=pathlib.Path, help="new directory for outputs")
    parser.add_argument("--large", default="none",
                        help="'all', 'none', or a comma-separated list of large fixture ids")
    parser.add_argument("--large-runs", type=int, default=2)
    parser.add_argument("--small-memory", default="2g")
    parser.add_argument("--large-memory", default="12g")
    parser.add_argument("--platform", default=None, help="docker --platform, e.g. linux/amd64")
    parser.add_argument("--emulated", action="store_true", help="record that the image runs under emulation")
    parser.add_argument("--schema", type=pathlib.Path,
                        default=pathlib.Path(__file__).resolve().parents[2] / "schemas" / "runner-result-v3.schema.json")
    args = parser.parse_args()

    out = args.results.resolve()
    out.mkdir(parents=True, exist_ok=False)
    scratch = out / "tampered-fixtures"
    fixtures = args.fixtures.resolve()
    large_dir = (args.large_dir or args.fixtures).resolve()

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
        "json_schema": args.schema.name,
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

    def run_args(name, runs, policy, variant=None, extra=()):
        command = ["run", "--fixture", "/fixtures", "--runs", str(runs), "--cache-policy", policy]
        if variant is not None:
            command += ["--variant", variant]
        return command + ["--output", f"/results/{name}.json", *extra]

    def expect_success(fixture, name, runs, policy, variant, memory, extra=(), need_reference=False,
                       arm=None, default_variant=False):
        output = out / f"{name}.json"
        assert not output.exists(), name
        result = docker_run(fixture, name, run_args(name, runs, policy, None if default_variant else variant, extra), memory)
        assert result.returncode == 0, f"{name}: exit {result.returncode}\n{result.stderr}"
        data = json.loads(output.read_text())
        if validator is not None:
            validator.validate(data)
        manifest = json.loads((fixture / MANIFEST[variant]).read_text())
        assert data["manifest"] == manifest, f"{name}: result manifest differs from {MANIFEST[variant]}"
        assert data["manifest_file"] == MANIFEST[variant] and data["variant"] == variant, name
        assert data["interface_version"] == 3 and data["benchmark_id"] == BENCHMARK_ID, name
        assert data["measurement_protocol"] == MEASUREMENT_PROTOCOL and data["cache_policy"] == policy, name
        assert data["build"]["implementation_revision"], name
        assert manifest["boundary_id"] == "before_heze_epoch_processing" and manifest["process_slot_completed"] is True
        assert manifest["state_slot"] == manifest["pq_epoch"] * manifest["slots_per_epoch"] - 1, name
        assert sha256_file(fixture / "state.ssz") == manifest["pre_state_sha256"], name

        experiment = data["experiment"]
        assert experiment["implementation_variant"] == IMPLEMENTATION_VARIANT[variant], name
        assert experiment["input_sha256"] == manifest["pre_state_sha256"], name
        assert experiment["expected_output_manifest"] == MANIFEST[variant], name
        if arm is not None:
            assert experiment["kind"] == "abc_transition_comparison" and experiment["arm"] == arm, (name, experiment)
            assert experiment["group_id"], name
            if arm in ("B", "C"):
                assert experiment["matched_input_id"], name
        if variant == "key-only":
            assert experiment["variant_definition"] == "orbit-key-only-v1", name

        validation = data["validation"]
        assert validation["pre_upgrade_root"] == manifest["expected_pre_upgrade_root"] and validation["scope"], name
        preprocessing = data["preprocessing"]
        prepared = policy in ("prepared", "prepared-cache-miss")
        assert preprocessing["status"] == ("measured" if prepared else "not_applicable"), name
        assert preprocessing["scope"] and preprocessing["notes"], name
        if prepared:
            assert preprocessing["duration_ms"] >= 0, name
        else:
            assert preprocessing["duration_ms"] is None, name

        rows = data["results"]
        assert len(rows) == runs, f"{name}: {len(rows)} rows for {runs} runs"
        for i, row in enumerate(rows):
            assert row["iteration"] == i, name
            assert row["run_kind"] == ("first-in-process" if i == 0 else "repeated-in-process"), name
            assert isinstance(row["upgrade_ms"], (int, float)) and row["upgrade_ms"] >= 0, name
            pre_upgrade = row["pre_upgrade"]
            assert pre_upgrade["status"] == "measured" and pre_upgrade["scope"] == "pre_epoch_snapshot_to_upgrade", name
            assert pre_upgrade["duration_ms"] > 0 and pre_upgrade["notes"], name
            # Epoch processing is inside category 2, never subtracted from it.
            assert 0 < pre_upgrade["process_epoch_ms"] <= pre_upgrade["duration_ms"], name
            assert sum(pre_upgrade["phases_ms"].values()) <= pre_upgrade["duration_ms"] * 1.001, name
            assert pre_upgrade["counts"]["validators_after"] >= pre_upgrade["counts"]["validators_before"], name
            # PQ cache maintenance ran in category 2, not inside the upgrade and not in setup.
            assert row["prepared_cache"]["legacy_key_reconcile_deferred_to_upgrade"] is False, name
            assert row["pre_upgrade_root"] == manifest["expected_pre_upgrade_root"], f"{name}: intermediate root mismatch"
            assert row["post_root"] == manifest["expected_post_root"], f"{name}: post root mismatch"
            counts = row["operation_counts"]
            if variant == "key-only":
                assert counts["registration_stage_inputs"] == 0 and counts["applied_consolidations"] == 0, name
            else:
                assert counts["registration_stage_inputs"] == counts["registrations"], name
            if need_reference:
                assert row["pre_upgrade_ssz_matches_reference"] is True, f"{name}: post-epoch SSZ not compared"
                assert row["post_ssz_matches_reference"] is True, f"{name}: post SSZ not compared"
            maintenance = pre_upgrade["pq_cache_maintenance"]
            added = pre_upgrade["counts"]["validators_added_by_pending_deposits"]
            if policy == "prepared":
                # Repeated trials restore the same cache: the only entries missing are the
                # validators this trial's epoch transition added.
                assert maintenance["validator_legacy_key_cache_stale"] == 0, name
                assert maintenance["validator_legacy_key_cache_missing"] == added, (name, maintenance)
            if policy == "prepared-cache-miss":
                assert maintenance["validator_legacy_key_cache_missing"] > added, (name, maintenance)
        assert output.stat().st_uid == os.getuid(), f"{name}: result is not owned by the invoking user"
        evidence["runs"].append({
            "fixture": fixture.name, "variant": variant, "arm": arm, "policy": policy, "runs": runs,
            "all_roots_match": True,
            "pre_upgrade_root": rows[0]["pre_upgrade_root"],
            "post_root": rows[0]["post_root"],
            "pre_upgrade_and_post_ssz_match_reference": True if need_reference else None,
            "pre_upgrade_ms": [round(r["pre_upgrade"]["duration_ms"], 3) for r in rows],
            "upgrade_ms": [round(r["upgrade_ms"], 3) for r in rows],
            "preprocessing_status": preprocessing["status"],
            "preprocessing_ms": preprocessing["duration_ms"],
            "peak_process_rss_bytes": rows[-1]["peak_process_rss_bytes"],
            "gomaxprocs": data["concurrency"]["gomaxprocs"],
        })
        print(f"PASS {name}", flush=True)
        return data

    def expect_failure(fixture, name, extra, description, code=None):
        before = {p.name for p in out.iterdir()}
        result = docker_run(fixture, name, extra, args.small_memory)
        assert result.returncode != 0, f"{name}: unexpectedly succeeded"
        if code is not None:
            assert result.returncode == code, f"{name}: exit {result.returncode}, expected {code}\n{result.stderr}"
        assert result.stderr.strip(), f"{name}: no diagnostic on stderr"
        new = {p.name for p in out.iterdir()} - before - {f"{name}.log"}
        assert not new, f"{name}: failed run left {new}"
        evidence["negative_tests"].append({"test": description, "exit_code": result.returncode, "result_file_left": False})
        print(f"PASS {name} (rejected, exit {result.returncode})", flush=True)

    # Help, advertised policies and variants, build provenance, labels.
    help_result = docker_run(fixtures, "help", ["--help"], args.small_memory)
    assert help_result.returncode == 0 and "cache-policy" in help_result.stdout and "--variant" in help_result.stdout
    policies = json.loads(docker_run(fixtures, "policies", ["policies"], args.small_memory).stdout)
    assert [p["name"] for p in policies] == POLICIES, policies
    variants = json.loads(docker_run(fixtures, "variants", ["variants"], args.small_memory).stdout)
    assert [v["name"] for v in variants] == VARIANTS, variants
    evidence["advertised_policies"] = [p["name"] for p in policies]
    evidence["advertised_variants"] = [v["name"] for v in variants]
    evidence["build"] = json.loads(docker_run(fixtures, "version", ["version"], args.small_memory).stdout)
    labels = evidence["image_labels"]
    assert labels["org.ethereum.pq-benchmark.interface.version"] == "3"
    assert labels["org.ethereum.pq-benchmark.benchmark-id"] == BENCHMARK_ID
    assert evidence["build"]["interface_version"] == 3

    # All 15 released correctness cases, each supported variant, every policy, with complete
    # post-epoch and post-upgrade SSZ comparison.
    cases = sorted(p for p in (fixtures / "correctness").iterdir() if p.is_dir())
    assert len(cases) == 15, f"expected 15 correctness cases, found {len(cases)}"
    assert {c.name for c in cases if (c / MANIFEST["key-only"]).exists()} == KEY_ONLY_CASES
    for case in cases:
        for variant in VARIANTS:
            if variant == "key-only" and case.name not in KEY_ONLY_CASES:
                continue
            for policy in POLICIES:
                extra = ("--cache-miss-tail", "2", "--cache-miss-corrupt", "3") if policy == "prepared-cache-miss" else ()
                expect_success(case, f"correctness-{case.name}-{variant}-{policy}", 3, policy, variant,
                               args.small_memory, extra, need_reference=True)
    by_name = {c.name: c for c in cases}
    base = by_name["new-validator-and-topup"]
    expect_success(base, "correctness-default-variant-is-full", 1, "prepared", "full", args.small_memory,
                   need_reference=True, default_variant=True)
    expect_success(base, "correctness-ten-runs", 10, "prepared", "key-only", args.small_memory, need_reference=True)

    # Failure behaviour.
    def tampered(kind, source=base):
        target = scratch / kind
        shutil.copytree(source, target)
        return target

    def edit_manifests(directory, edit):
        for name in MANIFEST.values():
            path = directory / name
            if path.exists():
                manifest = json.loads(path.read_text())
                edit(manifest)
                path.write_text(json.dumps(manifest))

    zero = "0x" + "00" * 32
    manifest_edits = {
        "wrong-post-root": ("incorrect expected_post_root rejected", lambda m: m.update(expected_post_root=zero)),
        "wrong-pre-upgrade-root": ("incorrect expected_pre_upgrade_root (intermediate Heze root) rejected",
                                   lambda m: m.update(expected_pre_upgrade_root=zero)),
        "wrong-pre-state-root": ("incorrect pre_state_root rejected", lambda m: m.update(pre_state_root=zero)),
        "missing-pre-upgrade-root": ("manifest without expected_pre_upgrade_root rejected",
                                     lambda m: m.pop("expected_pre_upgrade_root")),
        "unsupported-spec": ("unsupported spec_sha rejected", lambda m: m.update(spec_sha="a" * 40)),
        "format-1": ("format-1 (after-epoch) manifest rejected", lambda m: m.update(format_version=1)),
        "old-benchmark-id": ("after-epoch benchmark id rejected", lambda m: m.update(benchmark_id="pq-orbit-pr5989-b9bcbcc")),
        "after-epoch-boundary": ("after-epoch boundary_id rejected", lambda m: m.update(boundary_id="after_heze_epoch_processing")),
        "process-slot-not-completed": ("process_slot_completed false rejected", lambda m: m.update(process_slot_completed=False)),
        "wrong-slot": ("input slot that is not PQ_FORK_EPOCH * SLOTS_PER_EPOCH - 1 rejected",
                       lambda m: m.update(state_slot=m["state_slot"] + 1)),
        "checkpoint-role": ("diagnostic checkpoint artifact_role rejected by primary run",
                            lambda m: m.update(artifact_role="registration_stage_checkpoint")),
    }
    for kind, (description, edit) in manifest_edits.items():
        directory = tampered(kind)
        edit_manifests(directory, edit)
        for variant in VARIANTS:
            for policy in ("prepared", "cold"):
                name = f"neg-{kind}-{variant}-{policy}"
                expect_failure(directory, name, run_args(name, 2, policy, variant), f"{description} ({variant}, {policy})", 1)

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
    edit_manifests(rechecksummed, lambda m: m.update(pre_state_sha256=hashlib.sha256(state).hexdigest()))
    other_config = tampered("different-epoch-configuration")
    config = (other_config / "config.yaml").read_text()
    assert "EJECTION_BALANCE: '16000000000'" in config
    (other_config / "config.yaml").write_text(config.replace("EJECTION_BALANCE: '16000000000'", "EJECTION_BALANCE: '17000000000'"))
    for policy in ("prepared", "cold"):
        expect_failure(corrupt, f"neg-corrupt-{policy}", run_args(f"neg-corrupt-{policy}", 2, policy, "full"),
                       f"input checksum corruption rejected ({policy})", 1)
        expect_failure(rechecksummed, f"neg-rechecksummed-{policy}", run_args(f"neg-rechecksummed-{policy}", 2, policy, "full"),
                       f"corrupt input with a recomputed checksum rejected by root checks ({policy})", 1)
    expect_failure(truncated, "neg-truncated", run_args("neg-truncated", 1, "prepared", "full"), "truncated input rejected", 1)
    expect_failure(other_config, "neg-config", run_args("neg-config", 1, "prepared", "full"),
                   "configuration that differs from the pinned epoch-processing configuration rejected", 1)

    # Variant and oracle combinations.
    for case_name in sorted(set(by_name) - KEY_ONLY_CASES):
        name = f"neg-key-only-unsupported-{case_name}"
        expect_failure(by_name[case_name], name, run_args(name, 1, "prepared", "key-only"),
                       f"key-only variant rejected on full-only input {case_name}", 1)
    swapped = tampered("key-only-oracle-as-full", by_name["threshold-edges"])
    shutil.copyfile(swapped / MANIFEST["key-only"], swapped / MANIFEST["full"])
    expect_failure(swapped, "neg-key-only-oracle-as-full", run_args("neg-key-only-oracle-as-full", 1, "prepared", "full"),
                   "full variant refuses a key-only expected-output manifest", 1)
    swapped = tampered("full-oracle-as-key-only", by_name["threshold-edges"])
    shutil.copyfile(swapped / MANIFEST["full"], swapped / MANIFEST["key-only"])
    expect_failure(swapped, "neg-full-oracle-as-key-only", run_args("neg-full-oracle-as-key-only", 1, "prepared", "key-only"),
                   "key-only variant refuses a full expected-output manifest", 1)
    forged = tampered("forged-key-only-manifest", by_name["consolidations"])
    manifest = json.loads((forged / MANIFEST["full"]).read_text())
    manifest["experiment"] = {"kind": "abc_transition_comparison", "arm": "C", "implementation_variant": "key_only"}
    (forged / MANIFEST["key-only"]).write_text(json.dumps(manifest))
    for policy in ("prepared", "cold"):
        name = f"neg-forged-key-only-{policy}"
        expect_failure(forged, name, run_args(name, 1, policy, "key-only"),
                       f"key-only variant rejects a state with consolidation registrations even under a forged manifest ({policy})", 1)

    # Arguments.
    expect_failure(base, "neg-policy", run_args("neg-policy", 1, "warm"), "unsupported cache policy rejected", 2)
    expect_failure(base, "neg-v2-policy", run_args("neg-v2-policy", 1, "prepared-keys"), "unknown policy name rejected", 2)
    expect_failure(base, "neg-variant", run_args("neg-variant", 1, "prepared", "gasper"), "unsupported variant rejected", 2)
    expect_failure(base, "neg-variant-spelling", run_args("neg-variant-spelling", 1, "prepared", "key_only"),
                   "misspelled variant rejected rather than defaulted", 2)
    expect_failure(base, "neg-runs-zero", run_args("neg-runs-zero", 0, "prepared"), "--runs 0 rejected", 2)
    expect_failure(base, "neg-runs-negative", run_args("neg-runs-negative", -3, "prepared"), "negative --runs rejected", 2)
    expect_failure(base, "neg-runs-text", run_args("neg-runs-text", "x", "prepared"), "non-numeric --runs rejected", 2)
    expect_failure(base, "neg-unknown-flag", run_args("neg-unknown-flag", 1, "prepared", None, ("--fast",)), "unknown flag rejected", 2)
    expect_failure(base, "neg-no-output", ["run", "--fixture", "/fixtures", "--runs", "1", "--cache-policy", "prepared"],
                   "missing --output rejected", 2)
    expect_failure(base, "neg-diagnostic-command",
                   ["diagnose-registration-stage", "--fixture", "/fixtures", "--runs", "1", "--cache-policy", "prepared",
                    "--output", "/results/neg-diagnostic-command.json"],
                   "unsupported optional diagnose-registration-stage command fails explicitly", 2)
    expect_failure(base, "neg-existing-output",
                   ["run", "--fixture", "/fixtures", "--runs", "1", "--cache-policy", "prepared",
                    "--output", "/results/correctness-ten-runs.json"],
                   "existing output file not replaced", 1)
    shutil.rmtree(scratch)

    # Real incompatible artifacts, when supplied.
    if args.old_fixture is not None:
        old = args.old_fixture.resolve()
        assert json.loads((old / "manifest.json").read_text())["format_version"] == 1
        for variant in VARIANTS:
            name = f"neg-released-v0.1.0-fixture-{variant}"
            expect_failure(old, name, run_args(name, 1, "prepared", variant),
                           f"released v0.1.0 after-epoch fixture {old.name} rejected ({variant})", 1)
    evidence["diagnostic_checkpoints_rejected"] = []
    if args.diagnostics_dir is not None:
        for checkpoint in sorted(p for p in args.diagnostics_dir.resolve().iterdir() if p.is_dir()):
            name = f"neg-diagnostic-checkpoint-{checkpoint.name}"
            expect_failure(checkpoint, name, run_args(name, 1, "prepared", "full"),
                           f"registration-stage checkpoint {checkpoint.name} rejected by primary run", 1)
            evidence["diagnostic_checkpoints_rejected"].append(checkpoint.name)

    # Mainnet-sized inputs: every supported variant under the primary policy; each secondary
    # policy once per variant.
    large = []
    if args.large == "all":
        large = list(LARGE_FIXTURES)
    elif args.large != "none":
        large = [name.strip() for name in args.large.split(",") if name.strip()]
    secondary_done = set()
    results = {}
    for name in large:
        fixture = large_dir / name
        assert (fixture / "state.ssz").is_file(), f"large fixture {name} is not extracted"
        assert set(LARGE_FIXTURES[name]) == {v for v in VARIANTS if (fixture / MANIFEST[v]).exists()}, name
        for variant, arm in LARGE_FIXTURES[name].items():
            results[name, variant] = expect_success(fixture, f"large-{name}-{variant}-prepared", args.large_runs,
                                                    "prepared", variant, args.large_memory, arm=arm)
            if variant not in secondary_done:
                secondary_done.add(variant)
                for policy in ("prepared-cache-miss", "cold", "tree-warm"):
                    expect_success(fixture, f"large-{name}-{variant}-{policy}", 2, policy, variant, args.large_memory, arm=arm)
        if not (fixture / MANIFEST["key-only"]).exists():
            failing = f"neg-large-key-only-{name}"
            expect_failure(fixture, failing, run_args(failing, 1, "prepared", "key-only"),
                           f"key-only variant rejected on full-only large input {name}", 1)
    # B and C consume byte-identical input and share the epoch oracle; A and B of a group
    # share the group identity but not the input.
    for name in large:
        if (name, "key-only") in results:
            b, c = results[name, "full"], results[name, "key-only"]
            assert b["experiment"]["arm"] == "B" and c["experiment"]["arm"] == "C", name
            assert b["experiment"]["input_sha256"] == c["experiment"]["input_sha256"], name
            assert b["manifest"]["expected_pre_upgrade_root"] == c["manifest"]["expected_pre_upgrade_root"], name
            assert b["experiment"]["group_id"] == c["experiment"]["group_id"], name
    for group in ("matrix-moderate", "matrix-heavy"):
        if (f"{group}-A", "full") in results and (f"{group}-B", "full") in results:
            a, b = results[f"{group}-A", "full"]["experiment"], results[f"{group}-B", "full"]["experiment"]
            assert a["group_id"] == b["group_id"] and a["input_sha256"] != b["input_sha256"], group
    evidence["large_fixtures_checked"] = {name: list(LARGE_FIXTURES[name]) for name in large}
    evidence["correctness_cases_checked"] = {c.name: ["full", "key-only"] if c.name in KEY_ONLY_CASES else ["full"] for c in cases}
    evidence["memory_limits"] = {"correctness": args.small_memory, "large": args.large_memory}

    (out / "validation-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(f"All checks passed. Evidence: {out / 'validation-evidence.json'}")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 22), b""):
            digest.update(chunk)
    return digest.hexdigest()


def docker_output(arguments):
    return subprocess.run(["docker", *arguments], check=True, capture_output=True, text=True).stdout.strip()


if __name__ == "__main__":
    main()
