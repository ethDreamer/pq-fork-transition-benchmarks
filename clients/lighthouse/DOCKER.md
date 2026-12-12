# Container runner

The v0.3.1 image implements [container interface v3](../../docs/container-interface.md) for the [v0.3.1 pre-epoch fixtures](../../docs/RELEASE-v0.3.1.md). It carries these OCI labels:

- `org.ethereum.pq-benchmark.interface.version=3`
- `org.ethereum.pq-benchmark.measurement-protocol=v0.3.0`
- `org.ethereum.pq-benchmark.fixture-release=v0.3.1`
- `org.ethereum.pq-benchmark.variants=full,key-only`
- `org.ethereum.pq-benchmark.cache-policies=prepared,tree-warm,cold`

The [adapter README](README.md) describes the transition, the variants, the three categories and preparation availability.

The v0.1.0 and v0.2.0 images are unchanged. They implement older interfaces and after-epoch fixtures; see the [archived instructions](DOCKER-v0.2.0.md).

## Image

```sh
BENCH_IMAGE=ghcr.io/ethdreamer/pq-fork-transition-benchmarks/lighthouse:v0.3.1
docker pull "$BENCH_IMAGE"
```

The immutable multi-platform index and its native children are:

| Reference | Digest |
| --- | --- |
| index (`v0.3.1`, `sha-1794dfa835df5ddc808522641449badbcd57a52d`) | `sha256:b275409f377563bcd2960210311fa631743ee89713ca6c0c780797319b4268ab` |
| `linux/amd64` | `sha256:9ff70136055dac364a75724500af794a522abd2d704755cdd514b0be7564ce5c` |
| `linux/arm64` | `sha256:8c627e9b5cbf1e7ad44bb4e68b82f2fa9b4cb8eb067cf142d1c4ba9cba416a3d` |

Pin `ghcr.io/ethdreamer/pq-fork-transition-benchmarks/lighthouse@sha256:b275409f377563bcd2960210311fa631743ee89713ca6c0c780797319b4268ab` for reproducible use. Native validation evidence ([run 48906845015](https://github.com/ethDreamer/pq-fork-transition-benchmarks/actions/runs/48906845015)) and anonymous-pull checks are recorded in [published-images-v0.3.1.json](published-images-v0.3.1.json). Docker selects `linux/arm64` or `linux/amd64` automatically. Use the host's native architecture for performance.

## Fixtures

Download the v0.3.1 archives and verify them against the release `SHA256SUMS` before extracting:

```sh
release=https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/download/v0.3.1
mkdir -p downloads extracted results
for case in all-self matrix-moderate-A matrix-moderate-B matrix-heavy-A matrix-heavy-B; do
  curl --fail --location --output "downloads/pq-orbit-pr5989-b9bcbcc-pre-epoch-$case.tar.zst" \
    "$release/pq-orbit-pr5989-b9bcbcc-pre-epoch-$case.tar.zst"
done
cp benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/SHA256SUMS downloads/
python3 tools/verify_downloads.py downloads
for archive in downloads/*.tar.zst; do tar --zstd -xf "$archive" -C extracted; done
```

## A, B and C with prepared preparation

Arm A is the consolidation workload with the full variant. Arm B is the matched input with the full variant. Arm C is the **same B input** with `--variant key-only`, which reads `manifest-key-only.json`.

```sh
run_case() {  # run_case FIXTURE VARIANT OUTPUT
  docker run --rm --network none --read-only \
    --user "$(id -u):$(id -g)" --memory 12g --memory-swap 12g \
    --mount "type=bind,src=$PWD/extracted/$1,dst=/fixtures,readonly" \
    --mount "type=bind,src=$PWD/results,dst=/results" \
    "$BENCH_IMAGE" run --fixture /fixtures --variant "$2" \
    --cache-policy prepared --runs 10 --output "/results/$3.json"
}
run_case matrix-heavy-A full     heavy-A   # A
run_case matrix-heavy-B full     heavy-B   # B
run_case matrix-heavy-B key-only heavy-C   # C (identical B input)
```

Swap `heavy` for `moderate` to get the moderate matrix. `all-self` with `full` and `key-only` is the ordinary B/C control. `high-fan-in` and `low-participation*` are full-only stress cases; `key-only` rejects them.

Each output path must be new. On any failure the runner exits non-zero and writes no result.

Further invocations:

- Untimed differential check:

  ```sh
  docker run --rm --network none --read-only --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$PWD/extracted/matrix-heavy-B,dst=/fixtures,readonly" \
    --mount "type=bind,src=$PWD/results,dst=/results" \
    "$BENCH_IMAGE" verify-preparation --fixture /fixtures --variant full \
    --output /results/heavy-B-verify.json
  ```

- Build provenance:

  ```sh
  docker run --rm --entrypoint cat "$BENCH_IMAGE" /usr/local/share/pq-transition-bench/build-info.txt
  ```

- Secondary policies: replace `prepared` with `tree-warm` or `cold`.

## Measurement notes

The numeric UID/GID override lets you own the results. Fixtures are mounted read-only, and the image needs no network. The memory limit above is an example; mainnet-sized runs peak at about 5 GB process RSS.

For the fresh-process portion, launch ten containers with `--runs 1` and distinct output files. Then run one container with `--runs 10`, and keep first and repeated rows separate. Record:

- the image digest, platform and host CPU;
- the Docker version, CPU quota and memory limit;
- the VM resources when using Docker Desktop.

A Docker Desktop result measures a Linux VM. Keep builds, verification and other benchmarks stopped while measuring.

Report each category separately:

- `preprocessing`: category 1, once per process;
- `pre_upgrade.duration_ms`: category 2;
- `upgrade_ms`: category 3.

Setup, `post_root_ms` and teardown are separate. Do not present any sum as full client slot latency.

## Local build

```sh
docker buildx build --load --platform linux/arm64 \
  -f clients/lighthouse/Dockerfile -t pq-transition-bench:v0.3.1 .
# On an amd64 host use --platform linux/amd64.
```

The build pins:

- Lighthouse `b1a5f6cb5065a48bfeb9d1da918fa641877ef110`;
- the patch SHA-256;
- the Rust 1.91.0 image digest;
- the locked dependency graph.

Apt packages are not pinned bit for bit, so keep the image digest and the embedded build-info with your results.

`Dockerfile.dockerignore` keeps fixtures and results out of the build context. Cross-building under emulation is fine for correctness, but not for timing.

## Validation

The [publish workflow](../../.github/workflows/publish-lighthouse.yml) builds each architecture natively and validates it before pushing:

- [`conformance.py`](conformance.py): all 15 small cases with `full`; the 8 key-only cases with `key-only`; prepared, cold and tree-warm repetitions; `verify-preparation`; 23 failure cases including old-fixture rejection. Every result is schema-checked against `runner-result-v3.schema.json`.
- Mainnet-sized `matrix-heavy-B` with both variants.

The index refuses to overwrite existing tags. These are correctness checks, not a controlled performance comparison.
