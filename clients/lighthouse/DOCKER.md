# Container runner

This wrapper implements [container interface v1](../../docs/container-interface.md).
The OCI label `org.ethereum.pq-benchmark.interface.version=1` identifies that contract.

Build from the benchmark repository root using a checkout containing these Docker files.
They were added after the v0.1.0 fixture release; record the adapter checkout commit
and built image digest while continuing to use the unchanged v0.1.0 fixture archives.
The Dockerfile-specific ignore file keeps all large fixtures,
results and unrelated files out of the build context. No fixture is embedded in the
image, and no image publishing is required.

```sh
docker buildx build --load --platform linux/arm64 \
  -f clients/lighthouse/Dockerfile -t pq-transition-bench:v0.1.0 .
# On an amd64 host, use --platform linux/amd64 instead.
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
docker image inspect pq-transition-bench:v0.1.0 --format '{{.Id}}'
docker run --rm --entrypoint cat pq-transition-bench:v0.1.0 \
  /usr/local/share/pq-transition-bench/build-info.txt

docker run --rm --network none --read-only \
  --user "$(id -u):$(id -g)" --cpus 1 --memory 8g --memory-swap 8g \
  --mount "type=bind,src=$FIXTURE_DIR,dst=/fixtures,readonly" \
  --mount "type=bind,src=$RESULTS_DIR,dst=/results" \
  pq-transition-bench:v0.1.0 run --fixture /fixtures --runs 10 \
  --cache-policy cold --output /results/repeated.json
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

The timing contract is unchanged: all migration-specific key/index/committee work
is inside upgrade time; hashing and the limited local key/attesting-index caches are
separate. Containerization does not turn those caches into full client readiness.

## Validation status

The image was built and run on native `linux/arm64` under Docker Desktop
(Docker Engine 29.9.3), using Rust 1.91.0. All 11 small reference cases, a two-run
`tree-warm` case, and the full 2,422,256-validator `all-self` fixture matched their
independently verified expected roots. Read-only fixtures, a read-only root
filesystem, disabled runtime networking, a writable results mount, and the current
UID/GID override were exercised with a 1-CPU / 8-GiB container limit. A corrupted
input and an incorrect expected root both failed with exit code 1.

The pinned toolchain index supports `linux/amd64`, but that architecture has not
been built or runtime-tested here. These are correctness/runtime smoke checks,
not a controlled container performance comparison. See [validation evidence](docker-validation.json) for the
exact tested image ID, binary digest, labels and per-case root evidence.
