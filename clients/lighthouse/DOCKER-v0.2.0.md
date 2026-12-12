# Container runner (archived v0.2.0 instructions)

Archived for the v0.2.0 image and v0.1.0 after-epoch fixtures. The current interface-v3 image is described in [DOCKER.md](DOCKER.md).

The updated wrapper implements [container interface v2](../../docs/container-interface.md),
identified by OCI label `org.ethereum.pq-benchmark.interface.version=2`.
It supports `cold`, `tree-warm`, and `prepared-keys`. The last policy prepares only
public-key-dependent work, with separate preparation costs and timed final reconciliation.
The original v0.1.0 interface-v1 images remain available unchanged.

## Use the published image

```sh
BENCH_IMAGE=ghcr.io/ethdreamer/pq-fork-transition-benchmarks/lighthouse:v0.2.0
docker pull "$BENCH_IMAGE"
```

The immutable multi-platform digest is:

```text
sha256:01d50384e52641fa1f027da2ffe06f41c66ae9fa2b2ced2f725c61e34756fbde
```

Use `ghcr.io/ethdreamer/pq-fork-transition-benchmarks/lighthouse@sha256:01d50384e52641fa1f027da2ffe06f41c66ae9fa2b2ced2f725c61e34756fbde` to pin it.

Docker selects `linux/arm64` or `linux/amd64` automatically. Use a native architecture
for performance measurements. Publication digests and passing native validation evidence are recorded in
[published-images-v0.2.0.json](published-images-v0.2.0.json). Both architectures were
also pulled without registry credentials and passed prepared reference runs. The earlier baseline evidence is retained in
[published-images.json](published-images.json).

## Optional local build

Build from the benchmark repository root using a checkout containing these Docker files.
Record the adapter checkout commit
and built image digest while continuing to use the unchanged v0.1.0 fixture archives.
The Dockerfile-specific ignore file keeps all large fixtures,
results and unrelated files out of the build context. No fixture is embedded in the
image, and no image publishing is required.

```sh
docker buildx build --load --platform linux/arm64 \
  -f clients/lighthouse/Dockerfile -t pq-transition-bench:v0.2.0 .
# On an amd64 host, use --platform linux/amd64 instead.
BENCH_IMAGE=pq-transition-bench:v0.2.0
```

Use the architecture native to the host for performance measurements. Cross-building
may use emulation; an emulated benchmark is not comparable to a native run. The
source revision, integration-patch SHA256 and Rust images are pinned. Upstream has
no rust-toolchain file at this revision: the Rust 1.91.0 version comes from its
Dockerfile, and this wrapper pins the verified multi-platform OCI index digest. Cargo uses the locked dependency graph and an
optimized release build. Apt dependencies/runtime tags are not a complete
bit-for-bit reproducibility guarantee; retain the built image ID/digest and embedded
build-info file with results. An alternate toolchain is a separately labeled build.

Extract a verified fixture on the host and create a results directory you own:

```sh
mkdir -p results
FIXTURE_DIR="$PWD/extracted/all-self"
RESULTS_DIR="$PWD/results"
docker image inspect "$BENCH_IMAGE" --format '{{.Id}}'
docker run --rm --entrypoint cat "$BENCH_IMAGE" \
  /usr/local/share/pq-transition-bench/build-info.txt

docker run --rm --network none --read-only \
  --user "$(id -u):$(id -g)" --cpus 1 --memory 8g --memory-swap 8g \
  --mount "type=bind,src=$FIXTURE_DIR,dst=/fixtures,readonly" \
  --mount "type=bind,src=$RESULTS_DIR,dst=/results" \
  "$BENCH_IMAGE" run --fixture /fixtures --runs 10 \
  --cache-policy prepared-keys \
  --output /results/prepared.json
```

The numeric UID/GID override lets the current host user own the output. The default
image user is unprivileged. Fixtures are mounted read-only and only results are
writable. Do not use `--write-post` with that read-only fixture mount. The CPU/memory
values above are an explicit example policy, not a minimum-hardware claim.

For the fresh-process portion, launch ten separate containers with `--runs 1` and
distinct output filenames. Then run ten fresh-decode repetitions in one container
as above. Container startup and file decoding remain outside the program's primary
upgrade timer. Keep every raw JSON result and compare first/repeated runs separately.

Record the native host CPU model, image ID, platform, compiler/build info, Docker
version, CPU quota/cpuset, memory limit and Docker Desktop VM resources. A Docker
Desktop result measures a Linux VM and differs from the native macOS baseline.
The current runner reports serial migration/selection and no explicit Rayon
parallelism; CPU quotas can still throttle it. Keep verification, builds,
compression and other benchmarks stopped while measuring. `ru_maxrss` in the
results is the runner process's lifetime RSS, not total VM/cgroup memory and not
incremental migration allocation. A cgroup memory peak is a separate metric.

Use complete `prepared-keys` for the main comparison, without a prefix restriction.
The once-per-process `preprocessing` object measures new PQ key material.
`setup` separately records reconstruction of the existing Lighthouse operational
lookup. `pre_upgrade` explicitly reports `not_measured` with a null duration because
additional live final-block/epoch maintenance is not instrumented. All actual
upgrade work, including conservative final cache audit and first-use reserved-set
binding, remains in `upgrade_ms`. Do not claim a complete post-cutoff total.

Later identical trials reuse the reserved set; compare first and repeated runs
separately. `--preparation-prefix N`, `cold` and `tree-warm` are secondary experiments.
Prefix `2422254` creates two avoidable misses for the released mainnet fixtures:
both keys were already in source pending deposits. See [accounting and
availability](README-v0.2.0.md#three-category-accounting) for full limitations.

## Validation status

The updated runner is checked against all 11 small reference cases and all six
mainnet-sized expected roots. Its differential `verify-preparation` command checks
full output SSZ after unchanged preparation, missing keys, changed mutable fields,
and replaced/removed/reordered unfinalized registry suffixes, including cache reuse.
Native hosted builds must pass the small suite, prepared and empty-prefix repeated
runs, differential checks, result schema, invalid prefix arguments, wrong expected
root, and corrupt input before either architecture is pushed.

These are correctness/runtime checks, not a controlled cross-host performance
comparison. The original image's historical validation remains in
[docker-validation.json](docker-validation.json) and [published-images.json](published-images.json).
