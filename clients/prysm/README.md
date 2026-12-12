# Prysm adapter, interface v3 (pre-epoch boundary)

Experimental benchmark tooling. It measures the Heze-to-PQ fork transition in Prysm's state machinery; it is not a production fork implementation and is not part of upstream Prysm.

| | |
|---|---|
| Benchmark | `pq-orbit-pr5989-b9bcbcc-pre-epoch`, fixture release [v0.3.1](../../docs/RELEASE-v0.3.1.md), fixture format 2 |
| Interface | [container interface v3](../../docs/container-interface.md), measurement protocol v0.3.0, result schema `runner-result-v3` |
| Full upgrade | `potuz/consensus-specs@b9bcbcc1829e2e674492847542f7e61049f62678` |
| Key-only upgrade | `orbit-key-only-v1` as defined by [`tools/pre_epoch/key_only.py`](../../tools/pre_epoch/key_only.py) (baseline `ethereum/consensus-specs@ba67f6b06e2bfd082f0b70688c47b55c01b75a63`) |
| Prysm base | `OffchainLabs/prysm@773bf8233575af5d05aed92fba912244510e652a` |
| Integration | [`pq-transition-benchmark.patch`](pq-transition-benchmark.patch), SHA-256 `541892bc8e5ead0dfe487f44198e05346a4a4e177688bf520ef506ad22322805` |
| Image | `ghcr.io/ethdreamer/pq-fork-transition-benchmarks/prysm:v0.3.1` (see [DOCKER.md](DOCKER.md) for publication status and digests) |

The patch adds `tools/pq-transition-bench/` and two small read-only accessors to Prysm's state packages. It changes no consensus code.

## What one trial executes

Input: the released Heze state after the final slot's `process_slot`, immediately before `process_epoch` (`slot == PQ_FORK_EPOCH * SLOTS_PER_EPOCH - 1`). Every trial:

1. takes Prysm's copy-on-write copy of the pre-epoch state;
2. runs the complete Heze `process_epoch` with Prysm's own epoch-processing functions, in the order of Prysm's `processEpochGloas`;
3. increments the slot once;
4. runs the complete upgrade of the selected variant.

It does not replay `process_slot`, process a block or need a post-fork block.

### Epoch processing and the pinned draft

Prysm `develop` already implements the Heze epoch rules of the pinned draft (the Gloas order without `process_eth1_data_reset`, and pending deposits that skip new validators with BLS credentials). The two differences are handled by the adapter:

- Prysm's Heze state has no `validator_pq_registrations` and `builder_pq_registrations`. The adapter decodes the pinned 48-field state, keeps the two lists beside Prysm's native state, and computes pinned roots and SSZ by inserting them back.
- In the pinned draft `initiate_validator_exit` removes the validator's PQ registration. In `process_epoch` this is reached only through ejections in `process_registry_updates`. The adapter finds the registered validators that meet the ejection condition, checks after `process_registry_updates` that exactly those were exited, and applies `remove_validator_pq_registration` (first match, swap with last) in index order.

On all 15 released correctness cases the resulting post-epoch state is byte-identical to `reference-pre-upgrade.ssz`, and a test checks that the instrumented sequence and Prysm's `transition.ProcessEpoch` produce the same state.

## Upgrade variants

| `--variant` | Upgrade | Expected output |
|---|---|---|
| `full` (default) | The complete pinned PQ-Orbit `upgrade_to_pq`, including `process_validator_pq_registrations`: fork-time consolidations, sweep thresholds, credential updates and effective-balance capping. | `manifest.json` |
| `key-only` | The complete `orbit-key-only-v1` upgrade: the same function with the `process_validator_pq_registrations` call removed. A registration supplies only the validator's PQ key. | `manifest-key-only.json` |

Both variants run the whole transition from the same pre-epoch boundary and share one code path except for the registration-processing stage. Key-only is not the regular PQ-Gasper fork, does not load a post-consolidation checkpoint, and does not reinterpret consolidation registrations: an input with any registration whose `target_index != validator_index`, a repeated validator or a repeated PQ key is rejected (`validate_projection`), and the fixture must ship `manifest-key-only.json`. The selected variant is never inferred from the input, and each variant refuses the other's manifest.

Arms of the [A/B/C contract](../../docs/consolidation-experiments.md):

| Arm | Command | Input |
|---|---|---|
| A | `--variant full` | `matrix-moderate-A`, `matrix-heavy-A` (pending fork-time consolidations) |
| B | `--variant full` | `all-self`, `matrix-moderate-B`, `matrix-heavy-B` |
| C | `--variant key-only` | the same directory as B (byte-identical `state.ssz`) |

`high-fan-in` and the three `low-participation` inputs are full-only. The result's `experiment` object repeats the manifest's experiment metadata and adds the executed variant, the input checksum, the expected-output manifest used, the fixture release, the contract revision and the adapter revision. The optional `diagnose-registration-stage` command is not implemented and fails with exit status 2; the primary `run` rejects diagnostic checkpoints.

## The three timing categories

| Category | Field | Contents |
|---|---|---|
| 1 | `preprocessing` | PQ-only preparation that can finish before the final Heze block. Once per process. |
| 2 | `results[].pre_upgrade` | One interval per trial, from the supplied pre-epoch state to upgrade entry. Ordinary epoch processing is included; nothing is subtracted. |
| 3 | `results[].upgrade_ms` | The whole `upgrade_to_pq` call of the selected variant. |

Neither timed interval computes a state root. After the upgrade returns, the adapter hashes the post-epoch Heze state and the post-state and compares both roots with the manifest (`pre_upgrade_root_ms`, `post_root_ms`). This hashing is work a node must do before using the states; it is reported, not hidden, and is outside categories 2 and 3.

### Category 1: preparation

Built once, from inputs a node has before the final Heze block:

- the legacy XMSS key and legacy VRF root of every validator, and the legacy XMSS key of every builder (two SHAKE256 calls per key);
- the reserved-key set: a membership index over the validators' legacy XMSS keys;
- the `get_core_rank` tie-break hash of every validator index for the upgrade epoch;
- the reserved-key verdict of every validator registration.

Why this is available early: since Electra, validators enter the registry only in epoch processing, so the registry of the pre-epoch state is the registry the node has had for a whole epoch, and BLS keys never change. The selection seed of `PQ_FORK_EPOCH` is the RANDAO mix of two epochs earlier.

What is not assumed: builders and PQ registrations can change in the final block, and this runner prepares from the snapshot taken after it. Prepared data from them is therefore only a hint. A builder key that is not cached is derived inside the upgrade. A registration verdict is used only when the registration at that position is byte-identical to the prepared one, and is then still checked against the legacy keys of validators added afterwards; otherwise it is recomputed inside the upgrade. Hits and misses are reported per trial (`prepared_cache`). Balances, effective balances, statuses, thresholds, consolidation resolution, validator records and selection for `PQ_FORK_EPOCH + 1` are never prepared.

### Category 2: `pre_upgrade`

`pre_upgrade.phases_ms` splits the interval into sequential phases: the state copy, every `process_epoch` step, the slot increment, and three PQ-specific steps (`pq_registration_ejection_scan`, `pq_registration_removal_for_ejected_validators`, `pq_cache_maintenance`) plus `upgrade_input_view`, which exposes Prysm's validator and balance storage to the upgrade without copying it. `process_epoch_ms` is the part inside `process_epoch`.

`pq_cache_maintenance` is the incremental update for what the final epoch changed: every cached legacy key is checked against the post-epoch registry, keys of validators added by `process_pending_deposits` are derived and indexed, and stale entries are repaired. `pre_upgrade.pq_cache_maintenance` counts hits, missing, stale and dropped entries.

### Category 3: `upgrade_ms`

`upgrade_phases_ms` keeps the internal phases: registration filtering, validator migration, consolidation resolution and balance transfers, credentials and thresholds, builders/deposits/payments, attesting sets, proposer lookahead, and core/orbit selection. `operation_counts` gives the sizes, including `registration_stage_inputs` (0 for key-only) and `applied_consolidations`.

### Ordinary caches and setup

Reconstruction of ordinary Prysm caches from SSZ is untimed setup, as in a running node: the native state with its public-key map and, except under `cold`, its field tries. Prysm's process-global committee, sync-committee and balance caches are emptied before every trial and are not pre-warmed. File reads, checksums, decoding, input validation, cache restoration, forced garbage collection and all verification are setup; `setup` and `timing_definitions` in the result list them. No transition work runs there.

## Cache policies

| Policy | Role | Behaviour |
|---|---|---|
| `prepared` | primary | State decoded and hashed once; category-1 cache built once; every trial restores the cache to its prepared extent, then runs categories 2 and 3. |
| `prepared-cache-miss` | secondary | As `prepared`, with the cache made stale before each trial (`--cache-miss-tail`, `--cache-miss-corrupt`): repairs happen in category 2, registration verdicts are recomputed in category 3. |
| `cold` | secondary | Each trial decodes a fresh state; no hashing before the trial, no preparation. |
| `tree-warm` | secondary | `cold` plus pre-epoch state hashing before the trial. |

Repeated trials start from equivalent conditions: the shared pre-epoch state is never modified, the PQ cache is restored before each trial, global caches are emptied, and a garbage collection is forced. Verification happens after the timers of its own trial and touches only that trial's private states.

Each row also reports allocation and GC counts for both intervals, heap in use, GC pause time and peak RSS.

## Correctness

A run exits 0 only if, for every trial, the root of the post-epoch Heze state equals `expected_pre_upgrade_root` and the post-state root equals `expected_post_root` of the selected manifest. Roots are always computed from the produced states. Where a fixture ships reference states, the complete post-epoch and post-upgrade SSZ encodings are also compared byte for byte.

Checked before publication (see [`validation-v0.3.1.json`](validation-v0.3.1.json) and [DOCKER.md](DOCKER.md)):

- all 15 correctness cases with `full`, and the 8 that are valid for `key-only`, under all four policies: both roots and both SSZ encodings match in every trial;
- all nine large inputs with every supported variant;
- result JSON against `schemas/runner-result-v3.schema.json`;
- rejection of format-1 after-epoch fixtures, diagnostic checkpoints, wrong intermediate and final roots, corrupt input, differing configuration, invalid variant/manifest combinations and invalid arguments, with no result file left behind.

## Limitations and deviations

- Standalone tool on Prysm's state types, not a fork wired into Prysm's transition, fork schedule or storage. The PQ post-state is the adapter's own type with its own SSZ and hashing.
- Registration removal on ejection is applied after `process_registry_updates` rather than inside `initiate_validator_exit`; the result is identical on every released case, and the cost is in category 2.
- The pre-epoch root check and the post-epoch root use Prysm's field tries; the post-state's validator registry is hashed from scratch. Hashing is outside the timers by design.
- Preparation uses the post-final-block snapshot as a stand-in for earlier node state (see category 1). Its cost is measured in process, not as background work competing with a live node.
- The final block, `process_slot`, fork choice, database writes and networking are not measured.
- Fixture configuration must equal mainnet values for every setting Prysm knows, except fork epochs and versions; anything else is rejected.
- Timings from correctness runs and from Docker Desktop or emulation are not performance results.

## Build and run

See [DOCKER.md](DOCKER.md). Without Docker:

```sh
git clone https://github.com/OffchainLabs/prysm && cd prysm
git checkout 773bf8233575af5d05aed92fba912244510e652a
git apply /path/to/clients/prysm/pq-transition-benchmark.patch
go build -o pq-transition-bench ./tools/pq-transition-bench
PQ_BENCH_FIXTURES=/path/to/extracted go test ./tools/pq-transition-bench/   # expects extracted/correctness/
./pq-transition-bench run --fixture /path/to/extracted/matrix-heavy-B --runs 5 \
  --cache-policy prepared --variant key-only --output result.json
```
