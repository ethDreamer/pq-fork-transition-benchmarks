# v0.3.0: pre-epoch measurement contract

This is a **contract-only prerelease**. It publishes the new state boundary and reporting format first. New fixture assets, reference verification, fixture tooling, client adapters and Docker images remain subsequent work.

The input moves from after epoch processing to after the final slot's `process_slot`, immediately before final Heze `process_epoch`. Runners execute that epoch transition, increment the slot once, then apply `upgrade_to_pq`.

The categories are now (1) work possible before the final Heze block, (2) the complete pre-upgrade interval including ordinary epoch processing and cache maintenance, and (3) the upgrade. No baseline subtraction is required. Container interface v3 and result schema v3 distinguish this from the old meaning of category 2; the new fixture manifest format is v2.

The proposal pin is unchanged. Existing fixtures, roots, images and earlier tags are immutable and retain their old after-epoch meaning. They cannot be relabeled as v3 inputs or results. Archived measurement, reporting, container and fixture documentation remains linked from the current pages.

See the [new benchmark definition](../benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/README.md), [measurement contract](measurement.md), [reporting format](results.md) and [container interface](container-interface.md).
