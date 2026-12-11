#!/usr/bin/env python3
"""Package already verified artifacts; verify every decompressed archive member."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from run_suite import SCENARIOS

BENCHMARK = "pq-orbit-pr5989-b9bcbcc-pre-epoch"


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(file, value):
    file.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def archive(output, members):
    expected = {}
    with output.open("wb") as compressed:
        process = subprocess.Popen(["zstd", "-T2", "-3", "-q", "-c"], stdin=subprocess.PIPE, stdout=compressed)
        with tarfile.open(fileobj=process.stdin, mode="w|") as tar:
            for name, file in sorted(members):
                assert not name.startswith("/") and ".." not in Path(name).parts and file.is_file()
                info = tarfile.TarInfo(name)
                info.size = file.stat().st_size; info.mode = 0o644; info.mtime = 0
                with file.open("rb") as stream:
                    tar.addfile(info, stream)
                expected[name] = dict(bytes=info.size, sha256=digest(file))
        process.stdin.close()
        assert process.wait() == 0
    # Stream-decompress into hashes without trusting tar names or allocating SSZ.
    process = subprocess.Popen(["zstd", "-q", "-d", "-c", str(output)], stdout=subprocess.PIPE)
    seen = set()
    with tarfile.open(fileobj=process.stdout, mode="r|") as tar:
        for member in tar:
            assert member.isfile() and member.name in expected and member.name not in seen
            seen.add(member.name)
            stream = tar.extractfile(member)
            assert hashlib.file_digest(stream, "sha256").hexdigest() == expected[member.name]["sha256"]
            assert member.size == expected[member.name]["bytes"]
    assert process.wait() == 0 and seen == set(expected)
    return dict(name=output.name, bytes=output.stat().st_size, sha256=digest(output), contents=expected, archive_verification="All decompressed regular-file sizes and SHA-256 digests matched source files")


def files(folder, prefix, exclude=()):
    return [(str(Path(prefix) / f.relative_to(folder)), f) for f in folder.rglob("*") if f.is_file() and f.name not in exclude]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--release", default="v0.3.1")
    args = parser.parse_args()
    out = args.work / "release"; out.mkdir(exist_ok=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.repo, text=True).strip()
    metadata = args.repo / "benchmarks" / BENCHMARK
    catalog = dict(fixture_release=args.release, measurement_protocol="v0.3.0", interface_version=3, benchmark_id=BENCHMARK, tooling_revision=revision, fixtures=[], archives=[], matrix_groups=[])
    license_file = args.repo / "licenses/consensus-specs-CC0.txt"
    for name in SCENARIOS:
        folder = args.work / "fixtures" / name
        m = json.loads((folder / "manifest.json").read_text())
        evidence = json.loads((folder / "reference-verification.json").read_text())
        assert m["expected_post_root"] == evidence["post_root"]
        assert m["expected_pre_upgrade_root"] == evidence["pre_upgrade_root"]
        assert digest(folder / "state.ssz") == m["pre_state_sha256"]
        config = {str(f.relative_to(folder)): digest(f) for f in [folder / "config.yaml", folder / "config.json", *sorted((folder / "presets").glob("*.yaml"))]}
        for filename in ("manifest.json", "manifest-key-only.json"):
            path = folder / filename
            if path.exists():
                value = json.loads(path.read_text())
                value.update(fixture_release=args.release, reproduction_tool_revision=revision, configuration_sha256=config)
                if value.get("experiment", {}).get("kind") == "abc_transition_comparison":
                    group = value["experiment"]["group_id"]
                    control_name = "all-self" if group == "ordinary-self-v1" else "matrix-" + group.split("-")[0] + "-A"
                    control_hash = json.loads((args.work / "fixtures" / control_name / "manifest.json").read_text())["pre_state_sha256"]
                    value["experiment"].update(variant_definition_revision=revision, recipe_code_revision=revision, control_fixture_sha256=control_hash, matched_input_sha256=value["pre_state_sha256"] if value["experiment"]["arm"] in ("B", "C") else None)
                write_json(path, value)
        shutil.copyfile(license_file, folder / "CONSENSUS-SPECS-LICENSE.txt")
        m = json.loads((folder / "manifest.json").read_text())
        public = metadata / "fixtures" / name; public.mkdir(parents=True, exist_ok=True)
        for f in folder.glob("*.json"):
            shutil.copyfile(f, public / f.name)
        shutil.copyfile(folder / "config.yaml", public / "config.yaml")
        shutil.copytree(folder / "presets", public / "presets", dirs_exist_ok=True)
        asset = archive(out / f"{BENCHMARK}-{name}.tar.zst", files(folder, name))
        catalog["archives"].append(asset)
        catalog["fixtures"].append(dict(id=name, archive=asset["name"], input_sha256=m["pre_state_sha256"], input_root=m["pre_state_root"], pre_upgrade_root=m["expected_pre_upgrade_root"], full_post_root=m["expected_post_root"], key_only_post_root=json.loads((folder / "manifest-key-only.json").read_text())["expected_post_root"] if (folder / "manifest-key-only.json").exists() else None, counts=m["counts"], output_counts=m["output_counts"]))
        print("PACKAGED", name, asset["bytes"], flush=True)
    for group, a, b in (("ordinary-self-v1", None, "all-self"), ("moderate-preconsolidation-v1", "matrix-moderate-A", "matrix-moderate-B"), ("heavy-preconsolidation-v1", "matrix-heavy-A", "matrix-heavy-B")):
        bm = json.loads((args.work / "fixtures" / b / "manifest.json").read_text())
        cm = json.loads((args.work / "fixtures" / b / "manifest-key-only.json").read_text())
        assert bm["pre_state_sha256"] == cm["pre_state_sha256"] and bm["expected_pre_upgrade_root"] == cm["expected_pre_upgrade_root"]
        catalog["matrix_groups"].append(dict(group_id=group, A=a, B=b + "/manifest.json", C=b + "/manifest-key-only.json", matched_input_sha256=bm["pre_state_sha256"], shared_pre_upgrade_root=bm["expected_pre_upgrade_root"], mapping="Byte-identical Heze state.ssz, same epoch/config/seed; C validates unique self registrations and ignores only target/threshold metadata"))
    small = args.work / "correctness"
    for case in small.iterdir():
        if case.is_dir():
            shutil.copyfile(license_file, case / "CONSENSUS-SPECS-LICENSE.txt")
    catalog["correctness_cases"] = sorted(p.name for p in small.iterdir() if p.is_dir())
    catalog["archives"].append(archive(out / f"{BENCHMARK}-correctness.tar.zst", files(small, "correctness")))
    # Three useful serialized secondary checkpoints; all nine have checked metadata
    # and can be reproduced with suite.py verify. C is never one of these inputs.
    diagnostics = []
    for name in SCENARIOS:
        folder = args.work / "diagnostics" / name
        public = metadata / "diagnostics" / name; public.mkdir(parents=True, exist_ok=True)
        for f in folder.glob("*.json"):
            shutil.copyfile(f, public / f.name)
        if name in ("all-self", "matrix-heavy-A", "matrix-heavy-B"):
            shutil.copyfile(license_file, folder / "CONSENSUS-SPECS-LICENSE.txt")
            diagnostics += files(folder, "diagnostics/" + name, exclude=("pre-upgrade.ssz",))
    catalog["serialized_diagnostic_checkpoints"] = ["all-self", "matrix-heavy-A", "matrix-heavy-B"]
    catalog["archives"].append(archive(out / f"{BENCHMARK}-diagnostics.tar.zst", diagnostics))
    staging = args.work / "staging"
    inputs = files(staging, "generation-inputs")
    inputs += [("generation-inputs/mainnet.ssz", args.source), ("generation-inputs/CONSENSUS-SPECS-LICENSE.txt", license_file)]
    catalog["archives"].append(archive(out / f"{BENCHMARK}-generation-inputs.tar.zst", inputs))
    write_json(out / "catalog.json", catalog)
    sums = [f'{a["sha256"]}  {a["name"]}' for a in catalog["archives"]]
    sums.append(f'{digest(out / "catalog.json")}  catalog.json')
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    shutil.copyfile(out / "catalog.json", metadata / "catalog.json")
    shutil.copyfile(out / "SHA256SUMS", metadata / "SHA256SUMS")
    print("ALL ARCHIVES CONTENT-VERIFIED", flush=True)

if __name__ == "__main__":
    main()
