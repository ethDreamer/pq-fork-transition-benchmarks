# Prysm integration

An experimental Prysm adapter for the [PQ-Orbit upgrade benchmark](../../benchmarks/pq-orbit-pr5989-b9bcbcc/README.md). It implements `upgrade_to_pq` of the pinned draft ([`potuz/consensus-specs@b9bcbcc`](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678)) in Go inside the Prysm source tree, and exposes [container interface v2](../../docs/container-interface.md) with [three-category reporting](../../docs/results.md#three-category-reporting-format).

It is a benchmark adapter, not a Prysm PQ fork: there is no PQ block processing, networking, signing, database or fork-choice support, and nothing here is proposed for upstream Prysm.

| | |
| --- | --- |
| Prysm base | [`OffchainLabs/prysm@773bf8233575af5d05aed92fba912244510e652a`](https://github.com/OffchainLabs/prysm/commit/773bf8233575af5d05aed92fba912244510e652a) (`develop`) |
| Integration patch | [`pq-transition-benchmark.patch`](pq-transition-benchmark.patch), SHA-256 `e4ebb4e4b7f695d0447d73551dd273cf98cfa95618bee77b09431303c72e9109` |
| Go toolchain | 1.26.10, the version Prysm's `go.mod` requires at that commit |
| Fixtures | Release [v0.1.0](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.1.0), unchanged |
| Measurement protocol | v0.2.0, documentation at repository commit `c12c263c3829a46e4702cc8060449e882272df44` |
| Container | [Docker instructions and published image](DOCKER.md) |

## What the patch adds

- `tools/pq-transition-bench/`: the runner (a `main` package) and its tests.
- `beacon-chain/state/state-native/pq_bench.go`: three read-only accessors on Prysm's native `BeaconState` (compact validator registry, per-field hash tree roots, field positions). No existing Prysm Go code is changed; the only edit to an existing file is listing the new file in that package's `BUILD.bazel`.

### Schema compatibility

The fixture is the pinned draft's Heze `BeaconState`. Prysm at the base commit implements Heze from consensus-specs `v1.7.0-beta.5`, which has the same 44 fields at the same progressive-container positions but lacks the draft's two trailing EIP-8483 fields, `validator_pq_registrations` and `builder_pq_registrations`. The adapter therefore:

1. splits the fixture SSZ into Prysm's Heze encoding (dropping the two trailing offsets and their data) and the two registration lists;
2. decodes the first part with Prysm's generated Heze SSZ code into Prysm's native state (`state-native`, with its compact validator registry, multi-value slices and field tries);
3. recomputes the pinned pre-state root from Prysm's 44 native field roots plus the two registration-list roots in a 48-wide progressive container, and requires it to equal `manifest.pre_state_root`.

Step 3 is what establishes that the shared fields have identical schemas; it holds for all 17 released states. Prysm has no PQ state, so the PQ `BeaconState`, `Validator`, `Builder` and `AttestingSet` types, their hash tree roots and their SSZ encoding are defined by the adapter, using Prysm's progressive merkleization (`encoding/ssz`), vectorized pairwise hasher (`crypto/hash/htr`) and existing roots for unchanged types.

The image is specialized to this benchmark's mainnet preset. The fixture's `config.yaml` and `presets/` are read on every run: PQ configuration values (`PQ_FORK_VERSION`, `PQ_FORK_EPOCH`, `CORE_SIZE`, `ORBIT_SIZE`, `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY`) are taken from them, and every preset value the upgrade depends on must equal the compiled value or the run fails.

## Three-category accounting

The primary policy is `prepared`. What it does in each category:

| Category | Work in this implementation | Inputs | Reported as |
| --- | --- | --- | --- |
| **1. `preprocessing`** | (a) `compute_legacy_xmss_pubkey` and `compute_legacy_vrf_root` for every validator, and the legacy XMSS key of every builder; (b) a membership index over validators' legacy XMSS keys, for the reserved-key check; (c) the `get_core_rank` tie-break hash of every validator index for the upgrade epoch | (a), (b): BLS public keys only. (c): the `DOMAIN_ORBIT` seed of `PQ_FORK_EPOCH`, i.e. the RANDAO mix of epoch `PQ_FORK_EPOCH - 2` | `measured`; one wall-clock interval, once per process, with a per-step breakdown and retained bytes |
| **2. `pre_upgrade`** | None. No PQ-specific work is scheduled between the final Heze block and the upgrade, and none is added to block or epoch processing | — | `not_applicable`, with the reasoning in `notes` |
| **3. `upgrade_ms`** | Everything else: verifying and repairing the cache against the state, registration filtering, consolidation resolution, balances, credentials and thresholds, building the whole validator registry, builders, pending deposits, builder payments and withdrawals, PTC window, attesting sets and the proposer lookahead | The final pre-state and the cache | `measured` per run, with sequential phase timings and operation counts |

### Why the work is split this way

- **Legacy keys (category 1).** They are a function of a BLS public key, which never changes once a validator or builder is in the registry. A node can derive them as deposits are processed and keep them for the whole Heze fork. They are the dominant unprepared cost (two SHAKE256 calls for each of 2.4M validators, plus the index).
- **Core-rank hashes (category 1).** `get_core_rank` breaks effective-balance ties with `sha256(seed || index)`, and `get_seed(epoch, DOMAIN_ORBIT)` for the upgrade epoch reads the RANDAO mix of `PQ_FORK_EPOCH - 2`. That mix is final one full epoch before the last Heze block. Only hashes at the core's balance boundary are ever needed, so this cache matters little in the released scenarios; it is included because it is available and cheap.
- **Registration decisions, consolidations, balances (category 3).** The registration lists can still change in the final Heze block, and balances and effective balances change in the final epoch transition. The upgrade resolves them from the final state. They cost a few milliseconds each and are left in the timer rather than prepared speculatively.
- **Selection (category 3).** Candidates and effective balances depend on the registration outcome; the seeds for `PQ_FORK_EPOCH + 1` depend on the final block's RANDAO reveal.
- **Nothing in category 2.** The cache is not maintained by a hook in the final block or epoch transition. `upgrade_to_pq` instead verifies the cache against the state it is given — it compares every cached BLS key with the registry and the cached seed with the state's — and derives whatever is stale or missing, inside the timer. Every cost of this implementation that depends on the final block is therefore in `upgrade_ms`. `not_applicable` describes this design; it is not a measurement of a live chain, and the fixture, which is already after epoch processing, could not provide one.

### Precomputable work left in `upgrade_ms`

Stated so it is not mistaken for an inherent fork cost:

- The full comparison of cached BLS keys with the registry (about 5 ms for 2.4M validators on the development machine). A node could restrict it to validators added since the last finalized checkpoint.
- Building all 2.4M `pq.Validator` records, although the records of unregistered validators change only in their exit fields. A node could prebuild them.
- Registration filtering and index construction for registrations made before the final block.
- Hashing is not in `upgrade_ms` at all; see below.

### Assumptions of the prepared run

The harness prepares from the released final snapshot, because no earlier chain history exists for these synthetic fixtures. It therefore sees every key of the final registry and the final seed. On a live chain the final block's epoch transition can add validators, and a reorg can change the seed; those become cache misses. The secondary policy `prepared-cache-miss` measures that path: before every trial it removes the last `--cache-miss-tail` validators from the cache (default 1024), replaces `--cache-miss-corrupt` entries with the keys of a different BLS key (default 1024), and discards the rank hashes. The upgrade must then detect and repair all of it inside `upgrade_ms`, and still produce the expected root.

### Ordinary caches and harness setup

Reused as a running node would have them, and not charged to any PQ category: Prysm's native Heze state with built field tries (the pre-state root is computed once, reported as `pre_validation_ms`) and Prysm's validator pubkey-to-index map (used to re-key pending deposits). Reading and decoding the fixture is reported as `fixture_read_verify_ms` and `decode_ms`.

### Hashing

`upgrade_ms` ends when the complete post-state is returned. Its hash tree root is computed afterwards, for every iteration, from the produced state, and reported as `post_root_ms`; it is never replaced by the expected root. Roots of the 31 unchanged fields come from Prysm's cached field tries. The changed fields are hashed from scratch, which is dominated by the validator registry: every `pq.Validator` differs from its Heze record, so no validator trie can be reused. Read `upgrade_ms` and `post_root_ms` together when estimating time to a usable post-state.

## Cache policies

| Policy | Role | Behaviour |
| --- | --- | --- |
| `prepared` | Primary | Pre-state decoded and hashed once; migration cache built once; every trial reuses both |
| `prepared-cache-miss` | Secondary | `prepared`, with the cache made stale before every trial (outside all categories, reported as `cache_invalidation_setup_ms`) |
| `cold` | Secondary | Each trial decodes a fresh, uniquely owned pre-state; no pre-state hashing, no preparation; all derivations inside `upgrade_ms`; pre-state root verified after the upgrade |
| `tree-warm` | Secondary | `cold` plus explicit pre-state hashing before the upgrade (`tree_warmup_ms`) |

Any other policy is rejected with exit status 2. `pq-transition-bench policies` prints this list as JSON.

## State ownership

The decoded pre-state is immutable and, under the prepared policies, shared by all trials; nothing has to be restored between them. The spec mutates `pre` in `process_validator_pq_registrations` and then copies it. This implementation writes those mutations straight into the post-state: validator records go into a new registry, balances are copied only when a consolidation changes them, and unchanged fields are shared with the pre-state by reference, as Prysm's copy-on-write state does between a state and its successor. A test checks that repeated upgrades leave the pre-state untouched.

## Algorithms

The result must equal the literal spec; these are the places where the method differs:

- **Reserved-key check.** The spec scans a list of every validator's legacy key per registration. The adapter looks registrations up in a hash index over the cached legacy keys (seeded per process).
- **Consolidations and registrations.** Applied sequentially in list order with the spec's dictionary semantics (first-appearance order, last value wins).
- **Core selection.** Instead of sorting every eligible candidate by `get_core_rank`, effective balances are bucketed to find the balance at the core boundary; candidates above it are in, and only candidates exactly at it need the tie-break hash, of which the lowest are found with a histogram. The selected core is then sorted by the full rank. Falls back to a full sort for balances that are not whole increments. A randomized test compares this with a full sort.
- **Shuffling.** `compute_shuffled_index` is evaluated with per-seed pivots computed once; the implementation is tested against Prysm's.
- **Proposer sampling.** The 64 slots are sampled concurrently. Within a slot, shuffled positions are computed one at a time while few samples are needed; when the attempts approach the cost of shuffling the whole candidate list, the list is shuffled once with Prysm's whole-list swap-or-not and the rest are lookups. This bounds the low-balance scenarios' rejection sampling.
- **Builder payment quorum.** Uses the total active balance of the pre-state *as mutated* by registration processing, as the spec's evaluation order requires; computed only when a payment needs it.

Concurrency: data-parallel loops over `GOMAXPROCS` goroutines for cache verification, registration filtering, registry construction, candidate collection, rank hashing, orbit selection and proposer slots.

## Build and run without Docker

Prysm builds with the Go toolchain and a C compiler (cgo):

```sh
BENCH_REPO="$PWD"   # this repository
git clone --filter=blob:none https://github.com/OffchainLabs/prysm.git prysm-benchmark
cd prysm-benchmark
git checkout --detach 773bf8233575af5d05aed92fba912244510e652a
echo "e4ebb4e4b7f695d0447d73551dd273cf98cfa95618bee77b09431303c72e9109  $BENCH_REPO/clients/prysm/pq-transition-benchmark.patch" | shasum -a 256 -c -
git apply --check "$BENCH_REPO/clients/prysm/pq-transition-benchmark.patch"
git apply "$BENCH_REPO/clients/prysm/pq-transition-benchmark.patch"
go build -trimpath -o pq-transition-bench \
  -ldflags "-X main.buildAdapterRevision=$(git -C "$BENCH_REPO" rev-parse HEAD) -X main.buildPrysmRevision=$(git rev-parse HEAD)" \
  ./tools/pq-transition-bench
```

The patch adds no Bazel target for the tool; Prysm's Bazel build is unaffected and unused here.

```sh
mkdir -p results
./pq-transition-bench run --fixture /path/to/extracted/all-self --runs 10 \
  --cache-policy prepared --output results/all-self-prepared.json
```

The output file must not exist. Exit status is 0 on success, 1 on a failed run, 2 on invalid arguments. On any failure no result file is written.

Tests: `go test ./tools/pq-transition-bench/` runs the unit tests. With `PQ_BENCH_FIXTURES` set to a directory containing the extracted `correctness/` cases it also runs all 11 cases under every policy with byte-for-byte post-state comparison, the tamper tests and the argument tests.

## Result document

Beyond the fields the [schema](../../schemas/runner-result-v2.schema.json) requires:

- Top level: `preprocessing` and `pre_upgrade` (categories 1 and 2), `cache_policy_role`, `supported_cache_policies`, `invocation`, `build`, `concurrency`, `gc_policy`, `memory`, `state_policy`, `timing_definitions`, `upgrade_ms_summary` (count, first, median, min, max) and `upgrade_ms_summary_repeated_only`.
- Per row: the schema's optional timings (unmeasured ones are `null`), `upgrade_phases_ms`, `post_root_breakdown_ms`, `operation_counts` (registry size, registrations, accepted self registrations, applied consolidations, placeholder-key validators, ranked candidates, proposer sampling attempts and more), `prepared_cache` (hits, stale, missing, repaired), `gc`, and `post_ssz_matches_reference` (`true` when the fixture ships `reference-post.ssz` and the serialized post-state is identical, otherwise `null`).

`build.implementation_revision` is the commit of this repository the binary was built from; `build.prysm_base_revision` and `build.integration_patch_sha256` identify the Prysm source.

### Garbage collection and memory

The runner uses Go's concurrent collector with default settings (`GOGC=100`, no memory limit) unless the environment overrides them; the values in effect are recorded in `gc_policy`. `runtime.GC()` runs before each timed upgrade, outside the timer, so that garbage from setup and from the previous trial's post-state is not collected on the next trial's clock. Collection is not disabled during the upgrade: cycles and pause time inside the timer are reported per row and are part of `upgrade_ms`. The upgrade frees nothing synchronously; its temporaries and the previous post-state are reclaimed later.

`peak_process_rss_bytes` is the process-lifetime high-water mark from `getrusage`, sampled after each trial. It includes the fixture bytes, Prysm's protobuf decode and native state, pre-state hashing, preparation and its retained cache (about 340 MB for 2.4M validators), all earlier trials and post-state hashing. It is not container memory, not a per-trial peak and not upgrade-only allocation. Use one process per observation (`--runs 1`) for interpretable peaks. `gc.bytes_allocated_during_upgrade` is the allocation volume of one upgrade (about 460 MB for 2.4M validators), not a peak.

## Validation

See the [pre-publication validation evidence](validation.json). Evidence for the published images is recorded in `published-images.json` in this directory after publication.

- All 11 released correctness cases, under all four policies: expected post-state roots, and post-state SSZ byte-identical to `reference-post.ssz`.
- All six mainnet-sized fixtures: expected post-state roots under `prepared`; `all-self` also under the three secondary policies.
- Prepared-cache reuse across trials, and repair of missing, stale and surplus cache entries (unit test and `prepared-cache-miss`).
- Result schema, requested row count, contiguous indices and first/repeated labels.
- Corrupt and truncated inputs, a corrupted input with a recomputed checksum, an incorrect expected root, an unsupported spec, and invalid arguments all fail with a diagnostic and leave no result file.
- Container conformance: read-only fixtures, read-only root filesystem, no network, arbitrary numeric UID/GID, all capabilities dropped.

## Limitations

- Category 2 is `not_applicable` by this implementation's design, as explained above. No final-block or epoch-transition replay was performed; none is possible with the released after-epoch fixtures.
- Preparation is modeled from the final snapshot. The cache-miss policy exercises the repair path with synthetic staleness, not with a real earlier state.
- The adapter is standalone. A node integration would also have to maintain the cache across restarts and reorgs, build Prysm's committee and proposer caches for the new fork, and persist the post-state; none of that is measured.
- `post_root_ms` is a from-scratch hash of the changed fields and is separate from `upgrade_ms`.
- Timings from different hosts are not comparable, and container runs under Docker Desktop measure a Linux VM.
