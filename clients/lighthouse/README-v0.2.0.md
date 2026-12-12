# Lighthouse integration (archived v0.2.0 instructions)

Archived for the v0.2.0 image and v0.1.0 after-epoch fixtures. The current interface-v3 adapter is described in [README.md](README.md).

The v0.2.0 standalone runner models advance PQ key preparation using Lighthouse's SSZ, persistent state collections and ordinary `PubkeyCache`. It implements the pinned PQ-Orbit upgrade at upstream Lighthouse `b1a5f6cb5065a48bfeb9d1da918fa641877ef110`. This is an experimental benchmark adapter, not a production Lighthouse fork or a full client-readiness measurement.

Use the [v0.2.0 integration patch](pq-transition-benchmark-v0.2.0.patch), [Docker instructions](DOCKER.md), and unchanged v0.1.0 fixtures. The [original patch](pq-transition-benchmark.patch) and v0.1.0 images remain available unchanged. Record the implementation revision, adapter checkout and image digest separately from the measurement-protocol and fixture versions.

## Main prepared run

```sh
BENCH_FIXTURE=/absolute/path/to/extracted/fixture
BENCH_RESULTS=/absolute/path/to/results
mkdir -p "$BENCH_RESULTS"
target/release/pq-transition-bench run \
  --fixture "$BENCH_FIXTURE" --runs 10 --cache-policy prepared-keys \
  --output "$BENCH_RESULTS/prepared.json"
```

`prepared-keys` is the default. The main comparison prepares complete eligible key material; omit `--preparation-prefix`. Every trial freshly decodes a uniquely owned state, while key material is reused across trials. First and repeated upgrades remain distinct.

## Three-category accounting

| Category | Lighthouse report |
| --- | --- |
| 1. Work possible before the final Heze block | `preprocessing`: measured deterministic legacy XMSS/VRF derivation and material storage, once per process |
| 2. Additional PQ work during/after the final block or epoch, before upgrade | `pre_upgrade`: **not measured**, duration `null`; this after-epoch fixture does not instrument live final-block/epoch cache-maintenance hooks |
| 3. Actual upgrade work | Per-row `upgrade_ms`, including final registry audit, reserved-set binding, remaining key repairs, all state changes and committee/proposer initialization |

Do not add categories 1 and 3 and call that a complete post-cutoff cost; category 2 remains unmeasured. The [shared reporting contract](../../docs/results.md) defines these boundaries.

`setup` separately measures reconstructing the ordinary lookup and extracting ordered pubkeys from SSZ. The runner uses upstream `types::PubkeyCache`, which [`add_validator_to_registry`](https://github.com/sigp/lighthouse/blob/b1a5f6cb5065a48bfeb9d1da918fa641877ef110/consensus/types/src/state/beacon_state.rs#L2394) already maintains. Its historical construction is not additional PQ work and is not charged to preprocessing.

This standalone adapter conservatively scans the final registry to validate the cached pubkey/index correspondence inside the upgrade. It constructs the reserved legacy-key membership set on the first upgrade and reuses it for later identical trials. `report.preparation_reconciliation.reserved_set_rebuilt` makes this distinction visible. A production maintained PQ cache could avoid much of this scan/set work; it is measured implementation overhead, not proven unavoidable final-block-dependent work. No work is silently moved outside the three categories or setup.

Registration validity, consolidation targets, balances, exits, thresholds, ranks and proposer selection always use the final state. Builder-key derivation and registration-index construction also remain in the upgrade; some of that work could be prepared further. The benchmark does not rerun ordinary block or epoch processing, and its limited post-state caches do not establish full beacon-node/validator-client readiness.

## Availability, reuse and robustness

All 2,422,254 source registry pubkeys match the final fixture prefix. The two additional validators' keys were already in source pending-deposit records 0 and 1. Thus complete public-key derivation can be modeled before the final block. [Provenance evidence](key-availability.json) records the source/fixture checksums and method. Preparing from the final fixture is still a simulation: it does not replay earlier state transitions or establish scheduling feasibility in a live client.

`--preparation-prefix N` deliberately omits keys and is a secondary robustness experiment. In particular, prefix `2422254` introduces two avoidable misses and is **not** the main comparison. `cold` and `tree-warm` are also secondary baselines. They account for preprocessing as not applicable while reporting final-epoch PQ maintenance as unmeasured.

`verify-preparation --fixture "$BENCH_FIXTURE" --output "$BENCH_RESULTS/reconciliation.json"` compares complete post-state SSZ with cold output and checks independently verified roots. It covers unchanged keys, missing prefixes, changed balances/registrations and replaced, removed or reordered unfinalized suffixes, followed by cache reuse.

The PQ retained-payload lower bound excludes the ordinary persistent lookup allocation, hash-table control/spare buckets and allocator overhead. Process lifetime RSS includes setup, preparation and retained state. Cache cleanup is reported separately. Keep first/subsequent samples and reuse policies distinguishable.

## Build from source

```sh
BENCH_REPO="$PWD"
git clone --filter=blob:none https://github.com/sigp/lighthouse.git lighthouse-benchmark
cd lighthouse-benchmark
git checkout --detach b1a5f6cb5065a48bfeb9d1da918fa641877ef110
git apply --check "$BENCH_REPO/clients/lighthouse/pq-transition-benchmark-v0.2.0.patch"
git apply "$BENCH_REPO/clients/lighthouse/pq-transition-benchmark-v0.2.0.patch"
# Use the implementation revision pinned by the adapter Dockerfile.
PQ_BENCH_REVISION="$(sed -n 's/^ARG PQ_BENCH_REVISION=//p' "$BENCH_REPO/clients/lighthouse/Dockerfile" | head -1)" \
  cargo build --release -p pq_transition_bench
```

Follow the upstream build prerequisites. The patch applies to that exact base, not arbitrary later Lighthouse branches. Its README includes fixture-generation and independent-reference tooling; clients consuming released fixtures do not need to regenerate them.

For a controlled comparison, use the included sequential launcher after correctness checks and builds finish:

```sh
python3 testing/pq_transition_bench/reference/run_protocol.py \
  --binary "$PWD/target/release/pq-transition-bench" \
  --fixture "$BENCH_FIXTURE" --output "$BENCH_RESULTS/protocol" \
  --cache-policy prepared-keys --fresh-processes 10 --repeated-runs 10
```

The output directory must be new. Preserve raw observations, environment/build metadata, all three categories, setup, hashing and cache costs. Do not infer p95 latency from these modest samples. The measured upgrade alone is not a full slot-boundary estimate.
