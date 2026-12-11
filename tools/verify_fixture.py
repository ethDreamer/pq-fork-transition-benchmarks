#!/usr/bin/env python3
"""Verify fixture file identity; SSZ roots still require a client implementation."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(directory, expected_spec=None, allow_unverified=False, manifest_name="manifest.json"):
    manifest = json.loads((directory / manifest_name).read_text())
    require(manifest.get("format_version") in (1, 2), "unsupported manifest format")
    require(manifest.get("artifact_role", "primary_pre_epoch_input") != "registration_stage_checkpoint",
            "diagnostic checkpoint is not a primary input")
    if manifest["format_version"] == 2:
        require(manifest.get("artifact_role") == "primary_pre_epoch_input", "invalid primary artifact role")
        require(manifest.get("benchmark_id") == "pq-orbit-pr5989-b9bcbcc-pre-epoch", "unsupported benchmark")
        require(manifest.get("boundary_id") == "before_heze_epoch_processing", "wrong input boundary")
        require(manifest.get("process_slot_completed") is True, "final process_slot must be complete")
        epoch, slots, slot = manifest.get("pq_epoch"), manifest.get("slots_per_epoch"), manifest.get("state_slot")
        require(all(type(x) is int for x in (epoch, slots, slot)) and epoch > 0 and slots > 0 and slot == epoch * slots - 1, "invalid pre-epoch slot relationship")
        require(re.fullmatch(r"0x[0-9a-f]{64}", manifest.get("expected_pre_upgrade_root", "")), "missing/invalid intermediate root")
        variant = manifest.get("experiment", {}).get("implementation_variant", "full")
        require(variant in ("full", "key_only"), "unsupported upgrade variant")
    require(bool(manifest.get("boundary")), "missing transition boundary")
    spec = manifest.get("spec_sha", "")
    require(re.fullmatch(r"[0-9a-f]{40}", spec), "invalid spec commit")
    if expected_spec is not None:
        require(spec == expected_spec, "fixture does not match requested spec commit")

    state = directory / "state.ssz"
    require(state.stat().st_size == manifest["pre_state_bytes"], "state size mismatch")
    digest = hashlib.sha256()
    with state.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    require(digest.hexdigest() == manifest["pre_state_sha256"], "state SHA-256 mismatch")
    require(re.fullmatch(r"0x[0-9a-f]{64}", manifest.get("pre_state_root", "")),
            "invalid pre-state root")

    post_root = manifest.get("expected_post_root")
    if post_root is None:
        require(allow_unverified, "no independently verified expected post-state root")
    else:
        require(re.fullmatch(r"0x[0-9a-f]{64}", post_root), "invalid expected post-state root")

    return {
        "file_identity": "verified",
        "scenario": manifest.get("scenario"),
        "spec_sha": spec,
        "pre_state_sha256": digest.hexdigest(),
        "pre_state_bytes": state.stat().st_size,
        "expected_post_root": post_root,
        "expected_pre_upgrade_root": manifest.get("expected_pre_upgrade_root"),
        "implementation_variant": manifest.get("experiment", {}).get("implementation_variant", "full"),
        "reference_verification": manifest.get("reference_verification"),
        "next_step": "Use the pinned schema/configuration to verify SSZ roots and run the upgrade. This tool checks file identity, not reference-proof validity or SSZ semantics.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--manifest", choices=["manifest.json", "manifest-key-only.json"], default="manifest.json", help="explicit full or key-only oracle; state.ssz is shared")
    parser.add_argument("--spec", help="required full specification commit")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="check experimental input bytes even without an expected output root")
    args = parser.parse_args()
    try:
        result = verify(args.fixture, args.spec, args.allow_unverified, args.manifest)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Fixture verification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
