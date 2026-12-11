#!/usr/bin/env python3
"""Check downloaded release archives against SHA256SUMS; allow a selected subset."""

import argparse
import hashlib
from pathlib import Path
import re
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    checked = 0
    try:
        for line in (args.directory / "SHA256SUMS").read_text().splitlines():
            expected, name = line.split(maxsplit=1)
            name = name.strip()
            if not re.fullmatch(r"[0-9a-f]{64}", expected) or Path(name).name != name:
                raise ValueError("invalid checksum entry")
            path = args.directory / name
            if not path.exists():
                continue
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != expected:
                raise ValueError(f"checksum mismatch: {name}")
            print(f"OK {name}")
            checked += 1
        if checked == 0:
            raise ValueError("no listed release archives found in this directory")
        print(f"Verified {checked} downloaded archive(s); absent archives were skipped.")
        return 0
    except (OSError, ValueError) as error:
        print(f"Download verification failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
