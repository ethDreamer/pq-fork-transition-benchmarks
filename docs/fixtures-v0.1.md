# Downloading and using fixtures

Choose a repository release first. The initial experimental suite is [v0.1.0](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.1.0), pinned to the PQ-Orbit draft commit `b9bcbcc1829e2e674492847542f7e61049f62678`.

Keep the fixture manifest, configuration, and expected roots together from one fixture release. A later measurement protocol or client adapter can explicitly target that release: protocol v0.2.0 and container interface v2 reuse the unchanged v0.1.0 fixture set. Record both versions. Requires Python 3, `curl`, `tar`, and `zstd` for the commands below.

## Start with the correctness suite

From your checkout of this repository:

```sh
mkdir -p downloads extracted
RELEASE_URL=https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/download/v0.1.0
curl --fail --location "$RELEASE_URL/SHA256SUMS" -o downloads/SHA256SUMS
curl --fail --location \
  "$RELEASE_URL/pq-orbit-pr5989-b9bcbcc-correctness.tar.zst" \
  -o downloads/pq-orbit-pr5989-b9bcbcc-correctness.tar.zst
python3 tools/verify_downloads.py downloads
zstd --decompress --stdout downloads/pq-orbit-pr5989-b9bcbcc-correctness.tar.zst \
  | tar -xf - -C extracted
python3 tools/verify_fixture.py extracted/correctness/all-self \
  --spec b9bcbcc1829e2e674492847542f7e61049f62678
```

The archive expands to `correctness/<case>/`. Every case includes its input, expected output SSZ, manifest, configuration, and presets. `correctness/validation-evidence.json` describes the independent checks. Run your implementation on all 11 cases and compare output roots; the expected output bytes are also available for debugging.

The verification helpers check downloaded file identity. They do not replace decoding the input, applying the transition, or checking its expected output root in your client.

## Download a performance scenario

For example, download all-self registration:

```sh
curl --fail --location \
  "$RELEASE_URL/pq-orbit-pr5989-b9bcbcc-all-self.tar.zst" \
  -o downloads/pq-orbit-pr5989-b9bcbcc-all-self.tar.zst
python3 tools/verify_downloads.py downloads
zstd --decompress --stdout downloads/pq-orbit-pr5989-b9bcbcc-all-self.tar.zst \
  | tar -xf - -C extracted
python3 tools/verify_fixture.py extracted/all-self \
  --spec b9bcbcc1829e2e674492847542f7e61049f62678
```

Use a fresh extraction directory for another release. `verify_downloads.py` checks whichever listed archives you downloaded; it skips absent archives, so downloading the entire suite is optional.

Each large archive expands to `<fixture-id>/` with:

```text
state.ssz
manifest.json
config.yaml
config.json
presets/*.yaml
reference-verification.json
SPEC-LICENSE.txt
```

`config.yaml` and `presets/` describe the effective spec configuration. `config.json` is a convenience summary for the benchmark. The mainnet-sized output state is not included: its independently computed expected root is in the manifest, and clients compute their own output.

The [catalog](../benchmarks/pq-orbit-pr5989-b9bcbcc/fixture-catalog.json) records archive checksums/sizes, input checksums/roots, and expected output roots. Small copies of the fixture metadata are also kept in Git for review.

## Run the benchmark

Implement the pinned Heze decoder and PQ upgrade in your client, or use the [Lighthouse integration](../clients/lighthouse/README.md). Do not advance another epoch or slot. Follow the [measurement contract](measurement-v0.2.md), which separates the upgrade from decoding, hashing, and cache construction.

Each fixture retains a mainnet-sized historical registry. Decompressed large states are approximately 326–383 MiB; the complete archive set is about 838 MiB compressed. Runtime memory is larger than file size and depends on the client and representation.
