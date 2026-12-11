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


def verify(directory, expected_spec=None, allow_unverified=False):
    manifest = json.loads((directory / "manifest.json").read_text())
    require(manifest.get("format_version") == 1, "unsupported manifest format")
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
        "reference_verification": manifest.get("reference_verification"),
        "next_step": "Use the pinned schema/configuration to verify SSZ roots and run the upgrade. This tool checks file identity, not reference-proof validity or SSZ semantics.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--spec", help="required full specification commit")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="check experimental input bytes even without an expected output root")
    args = parser.parse_args()
    try:
        result = verify(args.fixture, args.spec, args.allow_unverified)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Fixture verification failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
