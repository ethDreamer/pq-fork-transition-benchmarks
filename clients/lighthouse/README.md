# Lighthouse integration

The v0.3.1 Lighthouse runner implements [container interface v3](../../docs/container-interface.md), measurement protocol `v0.3.0` and the [v0.3.1 pre-epoch fixtures](../../docs/RELEASE-v0.3.1.md). It is built from upstream Lighthouse `b1a5f6cb5065a48bfeb9d1da918fa641877ef110` plus the [v0.3.1 integration patch](pq-transition-benchmark-v0.3.1.patch). The patch adds the standalone crate `testing/pq_transition_bench` at implementation revision `8ebc1f4e1fbc144ce9761481008e40e1b5ac6774`. This is an experimental benchmark adapter. It is not a production Lighthouse fork, and it does not measure full client readiness.

The published image is `ghcr.io/ethdreamer/pq-fork-transition-benchmarks/lighthouse:v0.3.1` (index `sha256:b275409f377563bcd2960210311fa631743ee89713ca6c0c780797319b4268ab`). Container usage is in [DOCKER.md](DOCKER.md). Build metadata is in [implementation-v0.3.1.json](implementation-v0.3.1.json). Historical v0.1.0/v0.2.0 patches, images, metadata and [instructions](README-v0.2.0.md) remain unchanged. They implement the old after-epoch boundary and do not accept v0.3.1 fixtures.

## Transition

Each trial starts from the supplied pinned Heze state at slot `E*32 - 1`, after `process_slot` and before epoch processing. It then:

1. runs the complete pinned Heze `process_epoch`;
2. increments the slot once;
3. runs one complete `upgrade_to_pq`.

There is no second `process_slot`, no post-fork block and no baseline subtraction. The runner checks:

- the input checksum, size, root and slot;
- the configuration digests and pinned values;
- the intermediate root after the slot increment, in an untimed correctness execution;
- the final root of every measured row.

On any mismatch, unsupported input or invalid argument it exits non-zero and writes no result file.

Lighthouse upstream Heze is reconciled with the pinned spec:

- **Schema.** The pinned Heze state drops the eth1/deposit-request fields and adds the two PQ registration lists. The handoff between schemas is a timed move of the same persistent lists.
- **Ejection.** Ejection in `process_registry_updates` swap-removes the validator's PQ registration in index order.
- **BLS-credential deposits.** A pending deposit for a new pubkey with BLS (`0x00`) withdrawal credentials does not create a validator. When the deposit window contains such a deposit, the runner splits upstream single-pass processing around a literal pinned `process_pending_deposits`. Both paths produce byte-identical SSZ on every released case.
- **No eth1 reset.** The pinned Heze has no `process_eth1_data_reset`.

## Variants and the A/B/C matrix

`--variant` is required and is never inferred.

| Arm | Fixture | Variant | Oracle |
| --- | --- | --- | --- |
| A | `matrix-moderate-A`, `matrix-heavy-A` | `full` | `manifest.json` |
| B | `matrix-moderate-B`, `matrix-heavy-B`, ordinary control `all-self` | `full` | `manifest.json` |
| C | the identical B input | `key-only` | `manifest-key-only.json` |
| full-only stress | `high-fan-in`, `low-participation*` | `full` | `manifest.json` |

`key-only` implements `orbit-key-only-v1`, defined against baseline `ba67f6b06e2bfd082f0b70688c47b55c01b75a63`. It is the complete upgrade with the common Orbit logic, legacy-key migration, deposits, builders, attesting sets and proposer lookahead. It omits `process_validator_pq_registrations`: no consolidation resolution, transfers, exits, threshold credentials or effective-balance capping. Registrations have ordinary key semantics: unique self registrations with distinct keys, still filtered against reserved legacy keys.

The runner rejects invalid combinations:

- `key-only` without a key-only oracle, which covers arm A and the full-only stress cases;
- a key-only manifest whose input, input root or intermediate root differs from `manifest.json`;
- a non-B `manifest.json` paired with a key-only manifest;
- consolidation registrations under `key-only`;
- a key-only oracle passed to `full`;
- diagnostic checkpoints.

C is never computed as a checkpoint remainder. The optional `diagnose-registration-stage` command is not implemented and fails explicitly.

Results include:

- `variant` (`selected`, `implementation_variant`, `variant_definition`, baseline pin);
- `experiment` (the manifest's v3 experiment metadata plus observed intermediate and final roots);
- `manifest_file` and `manifest_sha256`;
- per-row `post_root` for the selected variant.

## Categories, policies and phases

| Category | Lighthouse report |
| --- | --- |
| 1. Work possible before the final Heze block | `preprocessing` (prepared policy): legacy XMSS/VRF derivation and storage, reserved-key set, ejection-candidate superset, registration index and key checks, core-rank tie hashes |
| 2. Pre-epoch snapshot through upgrade entry | `results[].pre_upgrade`, scope `pre_epoch_snapshot_to_upgrade` |
| 3. Complete upgrade | `results[].upgrade_ms` with `upgrade.phases_ms` |

Category 2 covers ejection-candidate filtering, slashings-cache maintenance, the Heze deposit-rule check, and the whole upstream epoch including required cache maintenance. It also covers registration removals, the slot increment, the schema handoff and timed residual PQ reconciliation (`pq_residual_reconciliation`).

Category 3 phases separate:

- legacy keys and the registration index;
- consolidation transfers (`resolve_and_apply_consolidations`);
- thresholds (`thresholds_and_balance_tree_updates`);
- migration (`validator_migration_and_tree_construction`);
- the pending-deposit rewrite;
- builders;
- state assembly;
- selection (`attesting_sets` and `proposer_lookahead`).

The transfer and threshold phases do not appear in key-only rows. Ordinary setup (decode, optional tree warmup, operational cache install), output hashing and the deferred milhouse list updates hashed with it (`post_root_ms`), post-state caches, invariants and teardown are reported separately and never subtracted.

`--cache-policy` is required:

- **`prepared`** (main comparison). Category 1 runs once per process. The ordinary operational caches a node already holds before the final block are built once as setup and cloned into each trial as persistent structures. These are the total active balance, progressive balances, committees, pubkeys, exit, slashings and epoch caches.
- **`tree-warm`.** The same operational caches as setup, plus an input tree hash before the timer. All PQ work happens at the boundary.
- **`cold`.** No pre-hash and no prebuilt caches, so category 2 also builds the caches that block processing would normally leave behind.

`tree-warm` and `cold` report `preprocessing` as `not_applicable`.

**Availability.** Each prepared input depends only on data fixed before the final block:

- immutable BLS pubkeys per index;
- the registration list, which epoch processing only shrinks;
- the RANDAO mix of epoch E-2 used by the orbit seed.

Activations assigned in the final epoch land after E, and exits and slashings only remove candidates.

**Invalidation.** Handled at the boundary and timed:

- Validators appended by deposits are derived into an overlay in category 2.
- The registration index is reused only if the boundary list is identical and no appended key collides with an accepted registration. Otherwise it is rebuilt inside category 3, and `upgrade.registration_index` reports which happened.
- Tie hashes are used only when the recomputed seed matches.
- A shorter registry aborts.

The overlay is cleared between trials, so repeated rows restore equivalent state and caches.

**Modeled assumption.** Preparation reads the supplied snapshot instead of replaying earlier blocks. It does not show that background scheduling is feasible in a live client.

`--preparation-prefix N` (prepared only) deliberately withholds key material as a robustness experiment. It is not the main comparison.

`verify-preparation --fixture DIR --variant full|key-only --output FILE` is an untimed differential check. It compares complete intermediate and post SSZ across:
- the fused and split epoch paths;
- cold, tree-warm and prepared policies;
- empty and short preparation prefixes;
- repetitions.

It also compares against the shipped reference SSZ when present.

## Build from source

```sh
BENCH_REPO="$PWD"
git clone --filter=blob:none https://github.com/sigp/lighthouse.git lighthouse-benchmark
cd lighthouse-benchmark
git checkout --detach b1a5f6cb5065a48bfeb9d1da918fa641877ef110
git apply --check "$BENCH_REPO/clients/lighthouse/pq-transition-benchmark-v0.3.1.patch"
git apply "$BENCH_REPO/clients/lighthouse/pq-transition-benchmark-v0.3.1.patch"
PQ_BENCH_REVISION="$(sed -n 's/^ARG PQ_BENCH_REVISION=//p' "$BENCH_REPO/clients/lighthouse/Dockerfile" | head -1)" \
  cargo build --release -p pq_transition_bench

FIXTURE=/absolute/path/to/extracted/matrix-heavy-B
target/release/pq-transition-bench run --fixture "$FIXTURE" --variant full \
  --cache-policy prepared --runs 10 --output results/heavy-B.json
target/release/pq-transition-bench run --fixture "$FIXTURE" --variant key-only \
  --cache-policy prepared --runs 10 --output results/heavy-C.json
```

Applying the patch to that exact base reproduces the implementation commit's tree byte for byte. The Docker build uses the pinned Rust 1.91.0 image and `cargo build --locked`.

For controlled comparisons, run `testing/pq_transition_bench/reference/run_protocol.py --variant ... --cache-policy prepared` after correctness checks and builds finish. It runs sequential fresh processes, then one repeated process, and summarises categories 2, 3 and their sum. Keep the raw JSON files, report first and repeated rows separately, and do not infer tail latency from small samples.

## Conformance tooling

- [`validate_result.py`](validate_result.py) checks one result against the v3 schema and its fixture manifest: identities, intermediate and final roots, variant labels, rows, categories and overlay restoration.
- [`conformance.py`](conformance.py) runs the publication suite against a local binary or an image. It covers:
  - all 15 small cases with `full` (prepared ×2 and cold);
  - the 8 key-only cases with `key-only` (prepared ×2 and cold);
  - tree-warm repetitions;
  - `verify-preparation` for every applicable case and variant;
  - 23 failure cases: an old after-epoch fixture, corrupt input, wrong input, intermediate and final roots, wrong boundary, slot, spec or configuration, invalid variant/fixture combinations, invalid arguments, an existing output and the unsupported diagnostic command.

## Limitations

- This is a standalone transition. Production caches after the fork are out of scope: signing, validator client, database, proposer service.
- Key material is deterministic structural data. There is no BLS or XMSS cryptography.
- Mainnet fixtures are synthetic boundary states. They are not a replay of a future canonical chain.
- Oracles are the released v0.3.1 roots, computed by the pinned Python specification. The runner never generates or edits them.
- Container results measure the Linux environment they run in. Docker Desktop runs a VM, and emulated architectures are not comparable.
