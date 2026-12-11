# PQ-Orbit: pre-epoch transition benchmark

**Experimental v0.3.1 fixtures and A/B/C reference variants; protocol v0.3.0. Compatible client images are not supplied.** Benchmark ID: `pq-orbit-pr5989-b9bcbcc-pre-epoch`.

The pinned proposal remains [potuz/consensus-specs@b9bcbcc1829e2e674492847542f7e61049f62678](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678). Use its mainnet configuration and exact Heze schema, epoch processing and PQ upgrade. This is a draft proposal, not an adopted Ethereum fork.

## Boundary

Snapshot at slot `E * SLOTS_PER_EPOCH - 1`, after the final slot's `process_slot` and immediately before `heze.process_epoch`. The final block, if present, has already been processed. Execute exactly one Heze epoch transition, increment the slot once, then apply `upgrade_to_pq` once. No post-fork block is needed.

The three measured categories are preparation possible before the final Heze block, the full pre-upgrade interval including ordinary epoch processing, and the upgrade itself. Unlike v0.2, category 2 is **not** a baseline-subtracted incremental PQ cost. See [measurement](../../docs/measurement.md), [reporting](../../docs/results.md), and [interface v3](../../docs/container-interface.md).

## Fixture status

The [v0.3.1 release](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.3.1) contains nine large inputs and fifteen small correctness cases. The [catalog](catalog.json) records the precise archive contents, counts, roots, checksums and three matched A/B/C groups. [Download instructions](../../docs/fixtures.md) explain full versus key-only manifests. Every input is generated before the final epoch; the pinned Python spec checks input, intermediate and variant-specific final roots.

The common proposal is pinned above; C's ordinary key-registration semantics come from `ethereum/consensus-specs@ba67f6b06e2bfd082f0b70688c47b55c01b75a63`. The executable [`orbit-key-only-v1` definition](../../tools/pre_epoch/key_only.py) preserves common Orbit behavior and rejects consolidation-bearing inputs. Its exact source revision/checksum is recorded with the oracles. The [reproduction recipe](../../tools/pre_epoch/README.md) documents synthetic history, queue protection, balance/status changes and reference optimizations.

Existing [after-epoch fixtures](../pq-orbit-pr5989-b9bcbcc/README.md) remain immutable and are not compatible. Scenario names do not establish state equivalence. The new snapshot improves epoch/cache-maintenance measurement but does not replay final-block processing or prove all modeled preparation was available earlier.

## A/B/C implementation comparison

The [matrix contract](../../docs/consolidation-experiments.md#primary-abc-comparison-matrix) defines A as the full upgrade with selected consolidations pending, B as the same full implementation with them already applied, and C as a complete key-only variant on B's logical input. B/C isolates upgrade code, A/B isolates workload effects with code fixed, and A/C combines them.

C uses existing key-only registration semantics with common PQ-Orbit behavior preserved. It must be explicitly pinned and independently verified, not assumed equivalent to the entire PQ-Gasper fork. B/C require valid ordinary key registrations; consolidation-only requests cannot simply be reinterpreted as independent registrations. Match their incoming states and epoch rules, but verify each arm's own final roots rather than forcing output equality.

The [checkpoint-based stage diagnostic](../../docs/consolidation-experiments.md#secondary-diagnostic-isolate-the-registration-processing-stage) is optional secondary evidence. Preconsolidation sensitivity provides controlled workloads. The release supplies pinned definitions, byte-identical B/C mappings and output oracles. Three secondary stage checkpoints are serialized; all large inputs have diagnostic derivation metadata. Client timing implementations are not included.
