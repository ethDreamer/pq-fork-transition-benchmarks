# Pre-epoch fixtures: v0.3.1

The [experimental v0.3.1 release](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.3.1) supplies pre-epoch inputs for protocol v0.3.0 / interface v3. **No published client image in this repository implements this boundary yet.** The [v0.1.0 after-epoch fixtures](fixtures-v0.1.md) and old images remain immutable and incompatible.

## Download a matched group

For the ordinary B/C control:

```sh
mkdir -p downloads extracted
gh release download v0.3.1 --repo ethDreamer/pq-fork-transition-benchmarks \
  --dir downloads --pattern SHA256SUMS --pattern catalog.json \
  --pattern pq-orbit-pr5989-b9bcbcc-pre-epoch-all-self.tar.zst
python3 tools/verify_downloads.py downloads
zstd -d -c downloads/pq-orbit-pr5989-b9bcbcc-pre-epoch-all-self.tar.zst | tar -xf - -C extracted
python3 tools/verify_fixture.py extracted/all-self
python3 tools/verify_fixture.py extracted/all-self --manifest manifest-key-only.json
```

For a complete heavy A/B/C group, download and extract `pq-orbit-pr5989-b9bcbcc-pre-epoch-matrix-heavy-A.tar.zst` and `pq-orbit-pr5989-b9bcbcc-pre-epoch-matrix-heavy-B.tar.zst`. B's directory contains **one `state.ssz` and two oracle manifests**: `manifest.json` for the full implementation, `manifest-key-only.json` for C. Select the variant explicitly in a compatible runner; never silently replace a root or feed a C oracle to the full upgrade. The moderate group follows the same naming.

The checker validates file identity and manifest boundaries, not SSZ semantics. A client must calculate the input, intermediate and its selected final root using the pinned schema/configuration.

## Inventory

| Input archive ID | Use |
| --- | --- |
| `all-self` | Ordinary self-registration B/C control; zero synthetic preconsolidation |
| `matrix-moderate-A` | Full upgrade, selected moderate transfers pending |
| `matrix-moderate-B` | All selected transfers pre-applied; shared B/C input |
| `matrix-heavy-A` | Full upgrade, selected heavy transfers pending |
| `matrix-heavy-B` | All selected transfers pre-applied; shared B/C input |
| `high-fan-in` | Full-only saturated fan-in stress; invalid for C |
| `low-participation` | Full-only 8192 low-balance self registrations |
| `low-participation-seed-1`, `low-participation-seed-2` | Deterministic selection-seed variants |

The [catalog](../benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/catalog.json) records exact input/variant roots, source counts, matched groups, sizes and checksums. Every primary archive includes canonical pinned Heze SSZ, format-v2 manifest, config/presets, licensing and Python-reference evidence. Small cases are in `…-correctness.tar.zst`; original source/staging inputs are in `…-generation-inputs.tar.zst`. The [generator/reference](../tools/pre_epoch/README.md) reproduces them without a historical beacon node.

The field `output_counts.remaining_valid_fork_consolidations` counts valid transfers pending at upgrade entry, before the full registration stage applies them.

## Boundary and variant identity

Inputs have `boundary_id: before_heze_epoch_processing`, `process_slot_completed: true`, and `state_slot == pq_epoch * slots_per_epoch - 1`. Execute final Heze epoch processing exactly once, increment the slot once, then run the selected complete upgrade. Do not call `process_slot` again or replay a block.

The intermediate `expected_pre_upgrade_root` is after epoch processing and the increment. B/C use identical input SSZ/config and the same Heze epoch oracle. C projects away only unsupported self-target/threshold registration metadata and preserves all other incoming fields. It rejects nonself entries or duplicate ordinary PQ keys. B/C final outputs may differ. The exact [C adapter](../tools/pre_epoch/key_only.py), baseline pin and common Orbit pin are supplied; C never uses a post-registration checkpoint.

## Optional diagnostic checkpoints

`…-diagnostics.tar.zst` contains `diagnostics/all-self`, `diagnostics/matrix-heavy-A` and `diagnostics/matrix-heavy-B`. Each has `checkpoint.ssz`, a distinct `registration_stage_checkpoint` manifest, config/presets and evidence. Check identity with:

```sh
python3 tools/verify_checkpoint.py extracted/diagnostics/matrix-heavy-A
```

These are **secondary stage-output checkpoints, not primary inputs or C fixtures**. The primary verifier rejects them. Complete full/remainder output hashes and roots were verified. Checkpoint serialization can change cache warmth, ownership and deferred tree work; it is not evidence of a precise timing delta. The catalog/repository also contains diagnostic metadata for the other inputs, reproducible with `suite.py verify`.

## Limits

Source state is finalized mainnet; later fork scheduling, skipped slots, registrations and selected preconsolidations are synthetic. No payload-by-payload preregistration history or alternative Heze lifecycle is claimed. Large reference runs use helper memoization/indexing checked against literal small cases, not an independently implemented production client. Preserve these caveats when sharing results. Full details are in the [release notes](RELEASE-v0.3.1.md) and [recipe](../tools/pre_epoch/README.md).
