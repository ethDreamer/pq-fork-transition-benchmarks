# Lighthouse integration

The initial implementation is a standalone benchmark crate added to Lighthouse at upstream commit `b1a5f6cb5065a48bfeb9d1da918fa641877ef110`. It uses Lighthouse's SSZ, persistent state collections, hashing, and existing preparation transitions, with explicit types and upgrade logic for the pinned PQ-Orbit draft.

It is an experimental implementation of the upgrade, not a production Lighthouse PQ fork. In particular, its optional key/committee caches do not establish full beacon-node or validator-client readiness.

The [integration patch](pq-transition-benchmark.patch) accompanies v0.1.0. It was checked against a clean Git index at the exact upstream base. Its SHA-256 is `24eb28d917cd6e6ccc2369db43d880548e880f7d876017e39d899871b76d0d97`.

For a public multi-platform image, optional local build, and mounted-fixture invocation, see [Docker instructions](DOCKER.md). The published container implements the [original interface v1](../../docs/container-interface-v1.md). It is an unprepared/tree-hash-warm baseline, not an implementation of advance migration preparation. The [preparation-aware v2 contract](../../docs/container-interface.md) allows other client strategies. Record the adapter commit/image digest and continue using the unchanged v0.1.0 fixtures.

## Build

Use the same release tag of this repository as your fixture bundle. Starting in that checkout:

```sh
BENCH_REPO="$PWD"
git clone --filter=blob:none https://github.com/sigp/lighthouse.git lighthouse-benchmark
cd lighthouse-benchmark
git checkout --detach b1a5f6cb5065a48bfeb9d1da918fa641877ef110
git apply --check "$BENCH_REPO/clients/lighthouse/pq-transition-benchmark.patch"
git apply "$BENCH_REPO/clients/lighthouse/pq-transition-benchmark.patch"
PQ_BENCH_REVISION="$(git -C "$BENCH_REPO" rev-parse HEAD)" \
  cargo build --release -p pq_transition_bench
```

Follow the pinned Lighthouse checkout's normal build prerequisites. Record the benchmark repository release, patch SHA-256, compiler version, build flags, and any local modifications alongside results. The patch is tied to the upstream base above and is not intended to apply to arbitrary later Lighthouse branches.

## Run an extracted fixture

```sh
BENCH_FIXTURE=/absolute/path/to/extracted/fixture
BENCH_RESULTS=/absolute/path/to/results
mkdir -p "$BENCH_RESULTS"
target/release/pq-transition-bench run \
  --fixture "$BENCH_FIXTURE" --runs 10 --cache-policy cold \
  --output "$BENCH_RESULTS/repeated.json"
```

`cold` means no explicit pre-state tree-hash warmup, not a cold CPU or cold OS page cache. The input is freshly decoded for every iteration. The runner identifies the first iteration separately from subsequent ones. Use the versioned manifest's expected root for correctness; the runner rejects a mismatch.

For independent process memory measurements, run separate processes with one upgrade each:

```sh
for trial in 1 2 3 4 5 6 7 8 9 10; do
  target/release/pq-transition-bench run \
    --fixture "$BENCH_FIXTURE" --runs 1 --cache-policy cold \
    --output "$BENCH_RESULTS/process-$trial.json"
done
```

The included launcher runs both modes sequentially and preserves raw output and separate summaries:

```sh
python3 testing/pq_transition_bench/reference/run_protocol.py \
  --binary "$PWD/target/release/pq-transition-bench" \
  --fixture "$BENCH_FIXTURE" --output "$BENCH_RESULTS/protocol" \
  --fresh-processes 10 --repeated-runs 10
```

The launcher output directory must not already exist. Run the launcher or the manual commands above; they are alternative ways to collect the same trial modes.

Run these sequentially, with fixture generation, reference verification, and compression stopped. The runner reports whole-process peak RSS. Linux `/usr/bin/time -v` or macOS `/usr/bin/time -l` can provide an independent process-level measurement; preserve its scope when reporting it.

An optional `--cache-policy tree-warm` run hashes the pre-state before the upgrade and records the warmup time separately. Keep these results separate from the default baseline. The initial runner consumes a uniquely owned state; it does not simulate a full client's retained shared snapshots.

The [measurement contract](../../docs/measurement.md) governs comparisons across clients. Phase timing and limited cache timings are diagnostic; the primary result is the complete upgrade time with its observed output root.

## Fixture preparation and reference verification

Clients using the release assets do not need to prepare states themselves. The integration patch includes preparation, scenario derivation, exact pinned wire types, and the Python reference-verification helpers under `testing/pq_transition_bench/`. Its README describes those optional workflows and their synthetic-history limitations.
