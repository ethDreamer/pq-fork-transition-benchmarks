#!/usr/bin/env python3
"""Package already verified artifacts; verify every decompressed archive member."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
from run_suite import SCENARIOS

BENCHMARK = "pq-orbit-pr5989-b9bcbcc-pre-epoch"
GENERATOR_REVISION = "600aa01953c3c3b94caa7a50d0398fd1276ccfd0"
DIAGNOSTIC_CASES = ("all-self", "matrix-heavy-A", "matrix-heavy-B")


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(file, value):
    file.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def read_json(file):
    return json.loads(file.read_text())


def verify_evidence(folder, diagnostic_folder):
    manifest = read_json(folder / "manifest.json")
    evidence = read_json(folder / "reference-verification.json")
    diagnostic = read_json(diagnostic_folder / "manifest.json")
    assert manifest["pre_state_root"] == evidence["input_root"] == diagnostic["source_input_root"]
    assert manifest["expected_pre_upgrade_root"] == evidence["pre_upgrade_root"] == diagnostic["pre_upgrade_root"]
    assert manifest["expected_post_root"] == evidence["post_root"] == diagnostic["expected_post_root"]
    assert manifest["pre_state_sha256"] == diagnostic["source_fixture_sha256"] == digest(folder / "state.ssz")
    assert evidence["checkpoint_root"] == diagnostic["checkpoint_root"]
    assert evidence["full_post_ssz_sha256"] == evidence["remainder_post_ssz_sha256"] == diagnostic["expected_post_ssz_sha256"]
    assert evidence == read_json(diagnostic_folder / "reference-verification.json")
    assert read_json(folder / "input-audit.json")["source_queues_unchanged"]
    if folder.name in DIAGNOSTIC_CASES:
        assert diagnostic["checkpoint_sha256"] == digest(diagnostic_folder / "checkpoint.ssz")
        assert diagnostic["checkpoint_bytes"] == (diagnostic_folder / "checkpoint.ssz").stat().st_size
    if folder.name.startswith("matrix-"):
        audit = read_json(folder / "matrix-recipe-audit.json")
        assert audit["selected_sources"] == manifest["experiment"]["parameters"]["selected_transfers"]
        assert audit["preserved_registry_and_indices"] and audit["no_remaining_B_fork_transfers"]
    if folder.name.startswith("low-participation-seed-"):
        audit = read_json(folder / "seed-audit.json")
        assert audit["randao_mutations"] == manifest["provenance"]["randao_mutations"]
    c_path = folder / "manifest-key-only.json"
    is_b = manifest.get("experiment", {}).get("arm") == "B"
    assert is_b == c_path.is_file()
    if is_b:
        c = read_json(c_path)
        c_evidence = read_json(folder / "reference-key-only-verification.json")
        assert c["experiment"]["arm"] == "C"
        for key in ("pre_state_sha256", "pre_state_root", "expected_pre_upgrade_root", "pq_epoch", "provenance"):
            assert c[key] == manifest[key], key
        assert c["expected_post_root"] == c_evidence["post_root"]
        assert c["pre_state_root"] == c_evidence["input_root"]
        assert c["expected_pre_upgrade_root"] == c_evidence["pre_upgrade_root"]
        assert c_evidence["variant_source_sha256"] == evidence["helper_source_sha256"]["key_only.py"]
        assert c_evidence["projection"]["registration_count"] == c_evidence["projection"]["distinct_pq_keys"]
        assert manifest["output_counts"]["remaining_valid_fork_consolidations"] == 0
    return manifest


def stamp_manifest(value, release, revision, config, fixtures):
    value.update(
        fixture_release=release,
        generator_implementation_revision=GENERATOR_REVISION,
        reference_implementation_revision=GENERATOR_REVISION,
        reproduction_tool_revision=revision,
        configuration_sha256=config,
    )
    experiment = value.get("experiment", {})
    if experiment.get("kind") == "abc_transition_comparison":
        group = experiment["group_id"]
        control_name = "all-self" if group == "ordinary-self-v1" else "matrix-" + group.split("-")[0] + "-A"
        if "recipe" in experiment:
            # The pinned generator writes a stale default in this redundant metadata
            # field. Its actual transformation uses the authoritatively recorded group size.
            experiment["recipe"]["parameters"]["original_group_size"] = experiment["parameters"]["group_size"]
        experiment.update(
            variant_definition_revision=GENERATOR_REVISION,
            recipe_code_revision=GENERATOR_REVISION,
            control_fixture_sha256=fixtures[control_name]["pre_state_sha256"],
        )
        if experiment["arm"] in ("B", "C"):
            experiment["matched_input_sha256"] = value["pre_state_sha256"]
        else:
            experiment.pop("matched_input_id", None)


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
    core = ["suite.py", "key_only.py", "epoch_reference.py", "indexed_pq.py", "small_cases.py", "reference_sources/key-only-fork.md"]
    subprocess.run(["git", "diff", "--exit-code", GENERATOR_REVISION, "--", *["tools/pre_epoch/" + name for name in core]], cwd=args.repo, check=True)
    from epoch_reference import f, g, h, p
    environment = dict(
        python_version=platform.python_version(),
        packages={d.metadata["Name"]: d.version for d in importlib.metadata.distributions()},
        generated_module_sha256={
            name + "/mainnet.py": digest(Path(module.__file__))
            for name, module in (("fulu", f), ("gloas", g), ("heze", h), ("pq", p))
        },
    )
    write_json(args.work / "staging/reference-environment.json", environment)
    metadata = args.repo / "benchmarks" / BENCHMARK
    catalog = dict(reference_environment=environment, generator_implementation_revision=GENERATOR_REVISION, fixture_release=args.release, measurement_protocol="v0.3.0", interface_version=3, benchmark_id=BENCHMARK, tooling_revision=revision, fixtures=[], archives=[], matrix_groups=[])
    catalog["count_semantics"] = {"output_counts.remaining_valid_fork_consolidations": "Valid transfers pending at upgrade entry, before application of the registration stage."}
    license_file = args.repo / "licenses/consensus-specs-CC0.txt"
    fixtures = {
        name: verify_evidence(args.work / "fixtures" / name, args.work / "diagnostics" / name)
        for name in SCENARIOS
    }
    for name in SCENARIOS:
        folder = args.work / "fixtures" / name
        config = {str(f.relative_to(folder)): digest(f) for f in [folder / "config.yaml", folder / "config.json", *sorted((folder / "presets").glob("*.yaml"))]}
        for filename in ("manifest.json", "manifest-key-only.json"):
            path = folder / filename
            if path.exists():
                value = read_json(path)
                stamp_manifest(value, args.release, revision, config, fixtures)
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
        if name in DIAGNOSTIC_CASES:
            shutil.copyfile(license_file, folder / "CONSENSUS-SPECS-LICENSE.txt")
            diagnostics += files(folder, "diagnostics/" + name, exclude=("pre-upgrade.ssz",))
    catalog["serialized_diagnostic_checkpoints"] = list(DIAGNOSTIC_CASES)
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
