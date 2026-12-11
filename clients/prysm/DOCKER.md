# Prysm container runner

The image implements [container interface v2](../../docs/container-interface.md), identified by the OCI label `org.ethereum.pq-benchmark.interface.version=2`. It contains one binary, `pq-transition-bench`, and no fixtures. What it measures and how the three categories are assigned is described in the [integration notes](README.md).

Supported cache policies: `prepared` (primary), `prepared-cache-miss`, `cold`, `tree-warm`. The label `io.ethdreamer.pq-benchmark.cache-policies` and `docker run --rm IMAGE policies` advertise them; anything else is rejected with exit status 2.

## Use the published image

```sh
BENCH_IMAGE=ghcr.io/ethdreamer/pq-fork-transition-benchmarks/prysm:v0.1.0
docker pull "$BENCH_IMAGE"
```

Digests and the native validation evidence of the published images are recorded in [published-images.json](published-images.json) once publication has completed.

Docker selects `linux/amd64` or `linux/arm64` automatically. Use a native architecture for performance measurements; never report emulated runs as native.

## Run

Download and verify fixtures as described in the [fixture instructions](../../docs/fixtures.md), then mount one extracted fixture read-only and a writable results directory:

```sh
mkdir -p results
docker run --rm --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" \
  --mount type=bind,src="$PWD/extracted/all-self",dst=/fixtures,readonly \
  --mount type=bind,src="$PWD/results",dst=/results \
  "$BENCH_IMAGE" \
  run --fixture /fixtures --runs 10 --cache-policy prepared \
  --output /results/all-self-prepared.json
```

- The runner needs no network, no writable root filesystem, no capabilities and no particular user; it writes only the output file (through a temporary file in the same directory).
- The output path must not exist. A failed run exits non-zero, prints the reason on standard error and leaves no result file. Exit status 2 means invalid arguments or an unsupported policy.
- Every iteration's post-state root is computed from the produced state and compared with the manifest's `expected_post_root`; a mismatch fails the run.
- A mainnet-sized fixture peaks at roughly 4–5 GiB of process memory. Under Docker Desktop, give the VM at least 8 GiB.
- `GOMAXPROCS` follows the container's CPU limit (Go 1.25+ reads the cgroup quota). The value used is recorded in `concurrency` in the result. `GOGC`, `GOMEMLIMIT` and `GOMAXPROCS` can be set with `--env`; `gc_policy` and `concurrency` record what was in effect.

Secondary policies:

```sh
# Repair path: 1024 missing and 1024 stale cache entries, no rank hashes, on every trial.
... run --fixture /fixtures --runs 10 --cache-policy prepared-cache-miss --output /results/miss.json
# Options: --cache-miss-tail N --cache-miss-corrupt N

# Unprepared baselines: fresh pre-state per trial, every derivation inside upgrade_ms.
... run --fixture /fixtures --runs 5 --cache-policy cold --output /results/cold.json
... run --fixture /fixtures --runs 5 --cache-policy tree-warm --output /results/tree-warm.json
```

Other commands: `policies` (supported policies as JSON), `version` (build provenance as JSON), `--help`. Build provenance is also in `/usr/local/share/pq-transition-bench/build-info.txt` and in the image labels.

### Reading the result

```sh
jq '{policy: .cache_policy,
     preprocessing: .preprocessing | {status, duration_ms},
     pre_upgrade: .pre_upgrade | {status, duration_ms},
     upgrade_ms: [.results[].upgrade_ms],
     post_root_ms: [.results[].post_root_ms]}' results/all-self-prepared.json
```

`preprocessing` is paid once per process; `upgrade_ms` is per trial; the first trial is labeled `first-in-process`. For a first-run distribution, start one process per observation with `--runs 1`.

## Build locally

From the repository root, on the architecture you want to measure:

```sh
docker buildx build --load \
  --build-arg ADAPTER_REVISION="$(git rev-parse HEAD)" \
  --file clients/prysm/Dockerfile \
  --tag pq-transition-bench-prysm .
```

The build:

1. starts from `golang:1.26.10-bookworm` and `debian:bookworm-slim`, both pinned by multi-platform index digest;
2. fetches `OffchainLabs/prysm` at exactly `773bf8233575af5d05aed92fba912244510e652a`;
3. checks the SHA-256 of [`pq-transition-benchmark.patch`](pq-transition-benchmark.patch) and applies it;
4. downloads Go modules, verified against Prysm's `go.sum`, with `GOTOOLCHAIN=local` so no other toolchain can be fetched;
5. runs the adapter's unit tests;
6. builds with `go build -trimpath -ldflags "-s -w"`, cgo enabled (Prysm's dependencies require it) and compiler optimizations on, recording the revisions and flags in the binary.

`Dockerfile.dockerignore` limits the build context to the Dockerfile and the patch. The build needs network access (Prysm source and Go modules); the resulting image does not. Module versions are pinned by Prysm's `go.sum`; Debian packages inside the pinned base images are not rebuilt. The build is not bit-for-bit reproducible across builders, so compare images by the recorded source revisions, not by digest.

## Validate an image

[`validate_container.py`](validate_container.py) runs an image the way a harness would and checks every result:

```sh
python3 -m venv /tmp/validator && /tmp/validator/bin/pip install 'jsonschema==4.25.1'
/tmp/validator/bin/python clients/prysm/validate_container.py \
  --image pq-transition-bench-prysm --fixtures extracted --results validation --large all
```

It covers the 11 correctness cases under all four policies (expected roots, post-state SSZ identical to `reference-post.ssz`, schema, row counts and labels), failure behaviour (wrong expected root, corrupt and truncated input, corrupt input with a recomputed checksum, unsupported spec, invalid arguments, existing output), and the selected mainnet-sized fixtures. It writes `validation-evidence.json` into the results directory. Its timings are not a controlled performance measurement.

## Publication

Images are built, validated and published by the repository's [`publish-prysm.yml`](../../.github/workflows/publish-prysm.yml) workflow on native `ubuntu-24.04` (AMD64) and `ubuntu-24.04-arm` (ARM64) runners, using the workflow's own package-scoped token. Each architecture is pushed only after the validation above passes on that architecture, and the multi-platform tags are created from the two validated images. The workflow refuses to replace an existing tag.

Tags: an immutable image version (`v0.1.0`, the Prysm image's own version line, unrelated to fixture release numbers) and `sha-<commit of this repository>`.
