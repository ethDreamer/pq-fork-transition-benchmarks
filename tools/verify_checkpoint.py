#!/usr/bin/env python3
"""Check a registration-stage checkpoint's file identity, not its SSZ semantics."""
import argparse
import hashlib
import json
from pathlib import Path


def verify(folder):
    m = json.loads((folder / "manifest.json").read_text())
    if m.get("artifact_role") != "registration_stage_checkpoint" or m.get("boundary_id") != "after_process_validator_pq_registrations":
        raise ValueError("not a registration-stage checkpoint")
    file = folder / "checkpoint.ssz"
    if file.stat().st_size != m["checkpoint_bytes"]:
        raise ValueError("checkpoint size mismatch")
    with file.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != m["checkpoint_sha256"]:
        raise ValueError("checkpoint checksum mismatch")
    return dict(file_identity="verified", checkpoint_root=m["checkpoint_root"], expected_post_root=m["expected_post_root"], note="Diagnostic-only input; never pass to primary run. Roots require semantic verification.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    print(json.dumps(verify(parser.parse_args().checkpoint), indent=2))
