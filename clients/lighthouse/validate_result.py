#!/usr/bin/env python3
"""Check a Lighthouse interface-v3 result against its fixture manifest and the v3 schema.

Usage: validate_result.py RESULT FIXTURE_DIR --variant full|key-only --policy POLICY --runs N
Requires jsonschema. Exits non-zero with a message on the first failed check.
"""
import argparse
import json
import pathlib
import sys

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "schemas/runner-result-v3.schema.json"
MANIFEST = {"full": "manifest.json", "key-only": "manifest-key-only.json"}
POLICIES = {"prepared", "tree-warm", "cold"}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def validate(result_path, fixture, variant, policy, runs):
    data = json.loads(pathlib.Path(result_path).read_text())
    Draft202012Validator(json.loads(SCHEMA.read_text())).validate(data)
    manifest = json.loads((fixture / MANIFEST[variant]).read_text())
    check(data["manifest"] == manifest, "result manifest differs from fixture manifest")
    check(data["manifest_file"] == MANIFEST[variant], "wrong manifest file")
    check(data["interface_version"] == 3, "interface version")
    check(data["measurement_protocol"] == "v0.3.0", "protocol")
    check(data["fixture_release"] == "v0.3.1", "fixture release")
    check(data["cache_policy"] == policy, "cache policy label")
    check(data["build"]["implementation_revision"], "implementation revision")
    v = data["variant"]
    check(v["selected"] == variant, "variant label")
    check(v["implementation_variant"] == {"full": "full", "key-only": "key_only"}[variant], "implementation variant")
    check(v["variant_definition"] == {"full": "full-pinned-orbit", "key-only": "orbit-key-only-v1"}[variant], "variant definition")
    if variant == "key-only":
        check(v["key_only_baseline_spec_sha"] == "ba67f6b06e2bfd082f0b70688c47b55c01b75a63", "baseline pin")
        check(v["projection"]["registration_count"] == v["projection"]["distinct_pq_keys"], "projection evidence")
    validation = data["validation"]
    check(validation["pre_upgrade_root"] == manifest["expected_pre_upgrade_root"], "intermediate root")
    check(validation["post_root"] == manifest["expected_post_root"], "correctness-execution final root")
    check(validation["input"]["input_root"] == manifest["pre_state_root"], "input root")
    check(validation["input"]["input_sha256"] == manifest["pre_state_sha256"], "input checksum")
    pre = data["preprocessing"]
    if policy == "prepared":
        check(pre["status"] == "measured" and pre["duration_ms"] >= 0, "prepared preprocessing must be measured")
        check(pre["duration_ms"] == pre["report"]["total_ms"], "preprocessing total")
        check(data["setup"]["status"] == "measured", "prepared setup")
    else:
        check(pre["status"] == "not_applicable" and pre["duration_ms"] is None, "unprepared preprocessing")
    experiment = manifest.get("experiment")
    if experiment:
        out = data["experiment"]
        for key, value in experiment.items():
            check(out.get(key) == value, f"experiment field {key}")
        check(out["execution"]["observed_post_root"] == manifest["expected_post_root"], "experiment observed root")
        check(out["execution"]["manifest_file"] == MANIFEST[variant], "experiment manifest file")
    rows = data["results"]
    check(len(rows) == runs, f"expected {runs} rows, found {len(rows)}")
    for index, row in enumerate(rows):
        check(row["iteration"] == index, "contiguous iteration indices")
        check(row["run_kind"] == ("first-in-process" if index == 0 else "repeated-in-process"), "run kind")
        check(row["post_root"] == manifest["expected_post_root"], f"row {index} post root")
        p = row["pre_upgrade"]
        check(p["status"] == "measured" and p["scope"] == "pre_epoch_snapshot_to_upgrade" and p["duration_ms"] >= 0, "category 2")
        check(p["duration_ms"] >= p["phases_ms"]["upstream_epoch_processing"], "category 2 contains epoch processing")
        check(row["upgrade_ms"] >= 0, "category 3")
        check(row["upgrade"]["variant"] == v["variant_definition"], "row variant")
        if variant == "key-only":
            check("resolve_and_apply_consolidations" not in row["upgrade"]["phases_ms"], "key-only ran registration stage")
            check(row["upgrade"]["applied_consolidations"] == 0, "key-only applied consolidations")
        if policy == "prepared":
            check(p["pq_reconciliation"] is not None, "prepared residual reconciliation")
            check(row["preparation_overlay_entries_restored"] == p["pq_reconciliation"]["derived_key_pairs"], "overlay restoration")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=pathlib.Path)
    parser.add_argument("fixture", type=pathlib.Path)
    parser.add_argument("--variant", choices=sorted(MANIFEST), required=True)
    parser.add_argument("--policy", choices=sorted(POLICIES), required=True)
    parser.add_argument("--runs", type=int, required=True)
    args = parser.parse_args()
    try:
        validate(args.result, args.fixture, args.variant, args.policy, args.runs)
    except Exception as error:  # noqa: BLE001 - report any failure as a check failure
        print(f"FAIL {args.result}: {error}", file=sys.stderr)
        sys.exit(1)
    print(f"PASS {args.result.name}")


if __name__ == "__main__":
    main()
