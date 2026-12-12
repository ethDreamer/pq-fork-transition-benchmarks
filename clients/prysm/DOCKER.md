# Prysm benchmark image, interface v3

Image: `ghcr.io/ethdreamer/pq-fork-transition-benchmarks/prysm`

| Tag | Interface | Fixtures | Status |
|---|---|---|---|
| `v0.3.1` | 3 | release v0.3.1 (pre-epoch, format 2) | published, see "Published images" below |

Tags are immutable: the publication workflow refuses to replace an existing tag. Record and use the digest for measurements.

The image contains only the runner (`/usr/local/bin/pq-transition-bench`) and `/usr/local/share/pq-transition-bench/build-info.txt`. It contains no fixtures, runs as UID/GID `65532:65532` by default, accepts any numeric `--user`, needs no network and no writable root filesystem.

Labels: `org.ethereum.pq-benchmark.interface.version="3"`, `org.ethereum.pq-benchmark.benchmark-id="pq-orbit-pr5989-b9bcbcc-pre-epoch"`, and under `io.ethdreamer.pq-benchmark.*` the spec, Prysm and adapter revisions, patch checksum, cache policies, variants, key-only definition, measurement protocol and fixture release.

## Fixtures

```sh
mkdir -p downloads extracted results
base=https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/download/v0.3.1
for name in all-self matrix-moderate-A matrix-moderate-B matrix-heavy-A matrix-heavy-B; do
  curl -fL --retry 3 -o "downloads/pq-orbit-pr5989-b9bcbcc-pre-epoch-$name.tar.zst" \
    "$base/pq-orbit-pr5989-b9bcbcc-pre-epoch-$name.tar.zst"
done
cp benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/SHA256SUMS downloads/
python3 tools/verify_downloads.py downloads
for archive in downloads/*.tar.zst; do tar --zstd -xf "$archive" -C extracted; done
```

## A, B and C with realistic preparation

`prepared` is the primary policy. One invocation runs one arm; use a new output path each time. B and C mount the same directory.

```sh
IMAGE=ghcr.io/ethdreamer/pq-fork-transition-benchmarks/prysm:v0.3.1   # or ...@sha256:<digest>
run() {  # run FIXTURE VARIANT OUTPUT
  docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$PWD/extracted/$1,dst=/fixtures,readonly" \
    --mount "type=bind,src=$PWD/results,dst=/results" \
    "$IMAGE" run --fixture /fixtures --runs 10 --cache-policy prepared \
    --variant "$2" --output "/results/$3.json"
}

# Heavy group
run matrix-heavy-A full     heavy-A      # A: full upgrade, pending consolidations
run matrix-heavy-B full     heavy-B      # B: full upgrade, pre-applied input
run matrix-heavy-B key-only heavy-C      # C: key-only upgrade, same input as B

# Moderate group
run matrix-moderate-A full     moderate-A
run matrix-moderate-B full     moderate-B
run matrix-moderate-B key-only moderate-C

# Ordinary B/C control
run all-self full     ordinary-B
run all-self key-only ordinary-C

# Full-only stress inputs
run high-fan-in full high-fan-in
```

Read `results[].pre_upgrade.duration_ms` (category 2: epoch processing, slot increment, cache maintenance), `results[].upgrade_ms` (category 3) and `preprocessing.duration_ms` (category 1). The large inputs need about 4 GiB of memory.

Other commands: `policies`, `variants`, `version`, `--help`. Secondary policies: `prepared-cache-miss`, `cold`, `tree-warm`.

## Reproducible build

From the repository root, at the adapter revision:

```sh
docker buildx build --load -f clients/prysm/Dockerfile \
  --build-arg ADAPTER_REVISION="$(git rev-parse HEAD)" -t pq-transition-bench-prysm .
```

The Dockerfile pins both base images by multi-platform digest (`golang:1.26.10-bookworm`, `debian:bookworm-slim`), fetches Prysm at `773bf8233575af5d05aed92fba912244510e652a`, verifies the patch checksum, applies it, runs the unit tests and builds with cgo, `-trimpath`, `-ldflags "-s -w"`, `CGO_CFLAGS="-O2 -D__BLST_PORTABLE__"`, `GOTOOLCHAIN=local` and `GOFLAGS=-mod=readonly`. Go's default optimizations and inlining are on. No CPU-specific flags are used, so the binary runs on any amd64 or arm64 host; build each architecture on a native host, not under emulation. `version` and `build-info.txt` report the revisions, flags, toolchain image and binary checksum.

## Validation

```sh
python3 -m venv /tmp/v && /tmp/v/bin/pip install 'jsonschema==4.25.1'
/tmp/v/bin/python clients/prysm/validate_container.py --image pq-transition-bench-prysm \
  --fixtures extracted --results validation --large all
```

The script runs the image with a read-only fixture mount, a read-only root filesystem, no network, all capabilities dropped and the caller's numeric UID/GID. It checks the 15 correctness cases with every supported variant and policy (both roots and both SSZ encodings), the nine large inputs with every supported variant, the v3 schema, cache behaviour across repeated trials, B/C input identity, and the failure cases, and writes `validation-evidence.json`. Options `--old-fixture` and `--diagnostics-dir` add rejection checks against a released v0.1.0 fixture and the released checkpoints.

[`publish-prysm.yml`](../../.github/workflows/publish-prysm.yml) builds on native `ubuntu-24.04` and `ubuntu-24.04-arm` runners, runs this validation with all large inputs on each, pushes the per-architecture images only if it passes, and then creates the multi-platform tag.

## Published images

Published by [workflow run 48907179268](https://github.com/ethDreamer/pq-fork-transition-benchmarks/actions/runs/48907179268) from adapter revision `f466e31a5ae3a22fdf3db9fea12fda866c70fe67`. Each architecture was built and fully validated (all correctness cases and variants, all nine large inputs, failure cases) on a native GitHub-hosted runner before it was pushed. The package is public; the digests below were read back anonymously.

| Reference | Digest |
|---|---|
| `v0.3.1`, `sha-f466e31a5ae3a22fdf3db9fea12fda866c70fe67` (multi-platform index) | `sha256:3338d8c893ada89990fbf07b3f7262fd3cdfdcda160361eb4e875784bbb6d794` |
| linux/amd64 (`sha-f466e31a5ae3a22fdf3db9fea12fda866c70fe67-amd64`) | `sha256:208d5ccfc38e4704b30ba6903cf78db82e83e9ad189cac272907fb2de9800f1a` |
| linux/arm64 (`sha-f466e31a5ae3a22fdf3db9fea12fda866c70fe67-arm64`) | `sha256:a768950461c4ab721b1504a820ad4ec2c0aaa650f9506b45264ab80c4633b334` |

```sh
docker pull ghcr.io/ethdreamer/pq-fork-transition-benchmarks/prysm@sha256:3338d8c893ada89990fbf07b3f7262fd3cdfdcda160361eb4e875784bbb6d794
```

The same record is in [`published-images-v0.3.1.json`](published-images-v0.3.1.json). The runners are shared virtual machines: their validation timings are not performance results.

## Local validation record

[`validation-v0.3.1.json`](validation-v0.3.1.json) is the evidence file of a complete run of the script (all correctness cases, failure cases, all nine large inputs, released v0.1.0 fixture and released checkpoints rejected) against a linux/arm64 build of this revision on Docker Desktop for macOS. It is a correctness record from a virtualized host and contains no performance results.
