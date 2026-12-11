# Pinned pre-epoch fixture generator and reference

These tools prepare data and compute correctness oracles. They are not client benchmark runners. Common spec: `potuz/consensus-specs@b9bcbcc1829e2e674492847542f7e61049f62678`; contract: `b31a6408f4fc698eff6d65083033113a8ca8ef88`. The executable key-only C definition is [`key_only.py`](key_only.py), `orbit-key-only-v1`, with ordinary registration semantics from `ethereum/consensus-specs@ba67f6b06e2bfd082f0b70688c47b55c01b75a63`.

## Reproduce the reference environment

Use Python 3.13 and the exact pinned proposal source. Its project metadata pins its Python dependencies; its generated modules must be rebuilt from the pin, not borrowed from a current checkout.

```sh
git clone https://github.com/potuz/consensus-specs.git spec
cd spec
git checkout b9bcbcc1829e2e674492847542f7e61049f62678
python3.13 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python -m pysetup.generate_specs --all-forks
cd ..
export PYTHONPATH="$PWD/spec/tests/core/pyspec"
PY="$PWD/spec/.venv/bin/python"
```

The release's generation-input bundle contains `mainnet.ssz`, `staging.ssz`, staging provenance and the configuration/presets template. Preserve the configuration: its synthetic Gloas/Heze fork epoch is 495294 and PQ epoch 495295, with PQ version `0xef000000` and the proposal's mainnet preset. The source Fulu snapshot is slot 15849408, root `0x4ea9ccebfcbc05206c482bac0b8f6d2c7d73678a032d7944534479e00f435784`. Source SHA-256 is recorded and enforced in the generator.

```sh
$PY tools/pre_epoch/suite.py prepare-source --source generation-inputs/mainnet.ssz \
  --template generation-inputs --output local-results/staging
$PY tools/pre_epoch/suite.py small --template generation-inputs \
  --output local-results/correctness
$PY tools/pre_epoch/suite.py generate --staging local-results/staging/staging.ssz \
  --template generation-inputs --scenario matrix-heavy-B --output local-results/matrix-heavy-B
$PY tools/pre_epoch/suite.py verify --fixture local-results/matrix-heavy-B \
  --output local-results/diagnostic-matrix-heavy-B
```

The verifier independently decodes the generated input, checks its SSZ root, executes pinned Heze epoch processing, increments the slot once, then runs the complete full upgrade. B inputs additionally get a complete C oracle from the identical post-epoch state. It separately derives a registration-stage checkpoint and validates full/remainder output equality by both root and SHA-256 of complete encoded SSZ. No client implementation's output is used as an oracle.

The release catalog records separate generator/reference and packaging revisions. At packaging, the nested `experiment.recipe.parameters.original_group_size` is set from the actual matrix `experiment.parameters.group_size` used by the pinned generator (8 for moderate, 256 for heavy). This corrects a redundant metadata field while preserving the SSZ bytes and roots.

## Exact C variant

C uses the same pinned Heze envelope and the common Orbit upgrade body. The adapter requires all registration records to be unique self registrations, projects away only `target_index` and `sweep_threshold`, applies the baseline reserved-key filter, and executes the entire common upgrade with the call to `process_validator_pq_registrations` removed. It retains common validator/key migration (including the existing unregistered-validator rule), deposit/builder migration, Orbit selection, proposer initialization and configuration. It does not run full PQ-Gasper or invent a rule for consolidation sources. Consolidation-bearing A inputs are rejected by C.

The common migration helpers are AST-checked against the baseline source, allowing only the declaration's constant-to-`config` lookup change for the unregistered withdrawability delay. C's output can differ from B because B still changes credentials/thresholds. C never starts at the diagnostic stage-output checkpoint.

## Generation recipe

All scenarios start from the same exact pinned Fulu→Gloas→Heze staging state. Registrations are inserted before advancing skipped slots to the final slot and calling its `process_slot`. There are no synthetic blocks. Saturated registrations satisfy individual request-state predicates and a valid self-first/nonself-overwrite ordering, but no payload-by-payload request history is replayed: the large registration count cannot be installed in the single synthetic epoch under the per-payload limit. These are workload fixtures, not a claim of that chain history's reachability.

The ordinary control (`all-self`) retains every eligible source's self registration and original withdrawal-cap threshold. The moderate/heavy groups use thresholds of 8192 and deterministically reserve targets from ascending safe validator indices. Ordinary pending-consolidation sources/targets, pending-withdrawal sources, and queued-deposit public keys are excluded from synthetic transfer-source selection. Moderate reserves one target per eight safe validators and chooses the first 25% of remaining sources; heavy reserves one per 256 and chooses all remaining sources. Sources are assigned round-robin to targets. Unselected validators keep unique self registrations.

A leaves these matching source→target registrations for the fork. B applies **all selected transfers** at the earlier staging boundary, removes the selected sources' registrations, and retains only ordinary self registrations. Balances are added to targets; source balance/effective balance becomes zero; sources exit in the preceding epoch and are withdrawable at staging; source participation and inactivity become zero. Targets get compounding credentials and effective balances capped at Heze's 2048 ETH. No validator record/index or queue entry is removed. Other staging fields, including already cached proposer/PTC lookahead, are retained; the subsequent pinned epoch shifts/refills those caches normally. This deliberate synthetic-state construction does not reconstruct the earlier committee history that a real consolidation lifecycle would have produced. The transformation preserves the total validator balance exactly. It is a declared synthetic workload, not an implementation or reachability claim for an alternative Heze consolidation mechanism. Subsequent epoch rewards/penalties need not conserve total balances.

The low-participation cases retain the first 8192 eligible active unslashed validators with 32 ETH effective balance. Seed variants change only two declared RANDAO entries before advancing slots, using `SHA256("pq-orbit-benchmark-seed-v1" || seed_id_LE64 || selected_epoch_LE64)` for selected epochs E and E+1. Already cached lookahead values are retained rather than replaying a changed earlier history; the final epoch and PQ upgrade calculate their new selections from the declared seeds. Other historical inputs are retained. High-fan-in is a separate full-only stress case; it is not valid for C.

## Reference optimizations and limits

`epoch_reference.py` keeps the pinned epoch control flow. It substitutes phase-scoped memoization for repeatedly hashing the entire registry as a cache key, native-integer swap-or-not permutation, indexed BLS lookup for pending deposits (updated on insertion), and omission of zero-valued balance writes. Memoization is disabled in phases that can mutate queried validator attributes. `indexed_pq.py` indexes registrations/deposits and memoizes selection inputs. None of these costs are benchmark timings.

Small cases compare complete SSZ with the literal spec through staging forks, epoch processing, full upgrade, C, and the diagnostic split. They cover new deposits and immediate top-ups, postponement/withdrawn/unfinalized deposits, registry activation/ejection/slashing, mature ordinary consolidations, stale/overwritten/legacy-key registrations, thresholds, withdrawals and builders. Large oracles use these checked substitutions; no separate client has yet cross-verified this new suite.

Serialized diagnostic checkpoints preserve logical state, not native tree/cache/ownership state. Restoring them can move deferred work and warm trees. They are secondary correctness artifacts and must never replace B/C primary inputs or imply an exact timing subtraction.
