# v0.3.1: pre-epoch fixtures and A/B/C reference variants

This experimental fixture release implements the **v0.3.0 measurement protocol / interface v3** at the pre-epoch boundary. It does not publish a new client runner or image. Lighthouse v0.2.0 and v0.1.0 fixture assets remain unchanged and incompatible with these inputs.

## Contents

- Nine mainnet-sized pre-epoch inputs, retaining the historical validator registry and indices.
- Three matched comparison groups: ordinary self-registration B/C, moderate A/B/C, and heavy A/B/C. B/C share byte-identical input SSZ and epoch configuration; each has a separate final-output oracle.
- Full-only high-fan-in and low-participation stress cases, with two deterministic seed variants.
- Fifteen small correctness cases, including complete input/intermediate/checkpoint/final SSZ and key-only outputs where the input is valid for C.
- Three serialized **secondary** registration-stage checkpoints (ordinary control and heavy A/B), plus verified diagnostic metadata and reproduction commands for every large input.
- Original finalized Fulu source and pinned Gloas/Heze staging inputs, configuration/presets, reproducible generation/reference tooling, checksums and licensing.

See the [catalog](../benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/catalog.json) for exact counts, roots, archive contents and SHA-256 values, and [download instructions](fixtures.md).

## Pins and scope

- Common proposal: `potuz/consensus-specs@b9bcbcc1829e2e674492847542f7e61049f62678`.
- Key-only registration semantics: `ethereum/consensus-specs@ba67f6b06e2bfd082f0b70688c47b55c01b75a63`.
- A/B/C contract: `b31a6408f4fc698eff6d65083033113a8ca8ef88`.
- Executable C definition: [`orbit-key-only-v1`](../tools/pre_epoch/key_only.py), with exact code revision and checksum recorded in manifests/evidence. Common Orbit behavior is preserved; this is not the full PQ-Gasper fork.

Inputs are at slot 15849439, after `process_slot` and before final Heze `process_epoch`. Consumers run the complete epoch, increment to slot 15849440, and execute their explicitly selected complete upgrade variant. Small cases use slots 319→320. Ordinary epoch processing remains in category 2; no baseline subtraction is allowed.

## Verification

The pinned Python spec verifies each input, the shared Heze intermediate and each variant's final output. Helper optimizations are checked against literal spec execution on complete small-state SSZ, including staging forks, epoch processing, both upgrade variants and the diagnostic split. For large diagnostics, complete full/remainder output SSZ hashes and state roots match. Archive contents are stream-decompressed and independently checked against source file sizes/hashes before upload; uploaded asset digests are checked separately.

An independent field-level audit of the serialized SSZ checks queue preservation across all large inputs, the full registry and balance transformations in the moderate and heavy A/B pairs, and the exact RANDAO mutations in both selection-seed controls.

These are Python-reference oracles, not a claim of independent agreement by multiple production clients. The release includes no client benchmark timings. Serialized checkpoints preserve logical state, not native cache warmth or deferred-work accounting.

## Synthetic-history limits

The input source is an actual finalized Fulu state. Subsequent Gloas/Heze upgrades, preregistrations, skipped slots, selected preconsolidations and seed changes are synthetic and explicitly recorded. The saturated registration population is not claimed to fit in the single modeled epoch's per-payload request limit. The preconsolidation recipe preserves balances at the transformation, historical records and unrelated queues; epoch rewards/penalties can subsequently change total balances. It is workload sensitivity, not an alternative Heze implementation or an adoption forecast. See the [complete recipe](../tools/pre_epoch/README.md).
