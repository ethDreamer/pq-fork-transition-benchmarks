# PQ-Orbit: pre-epoch transition benchmark

**Protocol v0.3.0 contract-only prerelease; no fixture assets or compatible client images yet.** Benchmark ID: `pq-orbit-pr5989-b9bcbcc-pre-epoch`.

The pinned proposal remains [potuz/consensus-specs@b9bcbcc1829e2e674492847542f7e61049f62678](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678). Use its mainnet configuration and exact Heze schema, epoch processing and PQ upgrade. This is a draft proposal, not an adopted Ethereum fork.

## Boundary

Snapshot at slot `E * SLOTS_PER_EPOCH - 1`, after the final slot's `process_slot` and immediately before `heze.process_epoch`. The final block, if present, has already been processed. Execute exactly one Heze epoch transition, increment the slot once, then apply `upgrade_to_pq` once. No post-fork block is needed.

The three measured categories are preparation possible before the final Heze block, the full pre-upgrade interval including ordinary epoch processing, and the upgrade itself. Unlike v0.2, category 2 is **not** a baseline-subtracted incremental PQ cost. See [measurement](../../docs/measurement.md), [reporting](../../docs/results.md), and [interface v3](../../docs/container-interface.md).

## Fixture status

New fixtures must be generated and independently verified at the input, post-epoch/post-slot-increment Heze checkpoint, and final PQ output. Seed scenario registrations before the checkpointed epoch transition. The intended scenario families are all-self, consolidation, high fan-in and low participation/seed variants, plus small correctness cases. Their final contents, counts, roots and checksums await generation; no new worst-case or equivalence claim is made here.

Existing [after-epoch fixtures](../pq-orbit-pr5989-b9bcbcc/README.md) remain immutable and are not compatible. Scenario names do not establish state equivalence. The new snapshot improves epoch/cache-maintenance measurement but does not replay final-block processing or prove all modeled preparation was available earlier.

## Consolidation comparison status

Direct consolidation phase costs and a defined no-consolidation paired comparison are separate outputs, scoped to the transition epoch and upgrade only. Earlier request handling and ongoing consolidation outside that transition are not benchmarked. The baseline definition and independently verified paired fixtures remain to be supplied; the old scenario set does not establish pure overhead. See the [comparison rules](../../docs/measurement.md#consolidation-comparisons).
