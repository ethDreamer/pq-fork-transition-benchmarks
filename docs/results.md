# Reporting results: pre-epoch protocol v0.3.0

**Contract-only prerelease; compatible fixtures and runners are pending.** Historical after-epoch results follow [v0.2 reporting](results-v0.2.md). A v3 report must not reuse the old fixture boundary or imply that old images implement the new measurement.

## Three-category reporting format

| Category | Field | Required accounting |
| --- | --- | --- |
| 1. Before the last Heze block | `preprocessing` | Earlier preparation, available inputs, measured costs, scope, reuse, and client-defined breakdown. |
| 2. After that block, before upgrade | Per-row `pre_upgrade` | Full measured interval from the pre-epoch snapshot through epoch processing, slot increment and cache maintenance. **Includes ordinary epoch work; no baseline subtraction.** |
| 3. Upgrade | Per-row `upgrade_ms` | Measured wall-clock milliseconds in `upgrade_to_pq`. |

For `preprocessing`, use `status` (`measured`, `not_measured`, or `not_applicable`), `duration_ms` (number or null), `scope`, and `notes`, plus any client-defined metadata. A measured incremental/concurrent preparation can use a documented breakdown instead of one misleading duration. Null denotes an unavailable or inapplicable single duration, not zero. Explain unavailable or inapplicable work. This object may be top-level for shared preparation or per-row; a row overrides the top-level object rather than adding to it.

Every row must contain its own measured `pre_upgrade` object, with nonnegative `duration_ms`, `status: measured`, `scope: pre_epoch_snapshot_to_upgrade`, and explanatory `notes`. This timer encompasses the complete Heze epoch transition and all work required between the supplied snapshot and upgrade entry. It cannot be replaced by a shared average, marked not applicable, or described as only the incremental PQ cost.

Client-defined fields can describe phase times, cache updates, counts and memory without a prescribed internal structure. If additional category-2 work occurs before the supplied snapshot (for example while processing the last block), describe it separately, including whether it was measured. Do not silently include a broader or narrower scope in the standard `pre_upgrade.duration_ms` field.

Keep `upgrade_ms` as the actual upgrade measurement. Label precomputable work left in categories 2 or 3 instead of deleting its cost. Sum categories 2 and 3 only for matching per-run scopes without overlap; this sum excludes final-block processing, `process_slot`, output hashing and other separately reported work.

## Identity and validation

Record protocol version, interface version, benchmark ID, fixture release/checksum, pinned spec/configuration, input boundary, client/adapter commits, toolchain/build flags, hardware, Docker/image digest, CPU/memory limits, allocator/GC and thread policy, operational-cache setup, state ownership and preparation assumptions. Do not include credentials or unrelated private host information.

A complete v3 container result contains:

- `interface_version: 3`, `measurement_protocol: v0.3.0`, `benchmark_id`.
- The complete format-v2 fixture `manifest`, including input slot, target epoch, exact boundary and expected intermediate/final roots.
- `cache_policy`, `build`, and category-1 reporting.
- `validation.pre_upgrade_root`: the observed root after epoch processing **and slot increment**, matching the manifest. `validation.scope` explains whether this came from a separate correctness execution or checks outside the timed intervals, including cache-warming effects.
- Per-row iteration/run-kind, measured `pre_upgrade`, `upgrade_ms`, and actual verified `post_root`.

Use the [v3 schema](../schemas/runner-result-v3.schema.json). It enforces the common boundaries and reporting envelope, while allowing client-specific additional fields. The [illustrative example](examples/pre-epoch-result.json) contains synthetic values and is not an observed result or runnable fixture.

## Supporting measurements

Preserve setup/decode, output-root, validation, post-upgrade-cache and cleanup timings when available, with overlap explained. Report unsupported metrics as unavailable. Include whole-process RSS with its lifetime scope; do not present it as upgrade-only memory. Keep first-run and repeated-run samples distinct and record any cache state carried forward across restored inputs.

Preserve raw observations and report sample count, median and range. Keep scenarios and selection seeds separate. Do not interpret the full category-2 interval as additional overhead relative to ordinary Ethereum epoch processing: it deliberately includes that processing.

## Consolidation-specific results

Keep the [registration-stage diagnostic and preconsolidation sensitivity](consolidation-experiments.md) in separate result sets.

For the diagnostic, use [registration-stage-diagnostic-v1.schema.json](../schemas/registration-stage-diagnostic-v1.schema.json) and preserve fixture/proposal identity, checkpoint derivation and verification, exact implementation/build policy, environment, setup/cache effects and paired full/remainder timings. The full `process_validator_pq_registrations` stage includes sweep-threshold and credential changes as well as consolidation. A checkpoint-derived `remainder_ms` must not replace the primary `upgrade_ms` or be called a complete transition. Report unavailable direct stage timing as null. Both final paths must match the same expected root; verify checkpoint and full post-state equality in correctness tests.

For sensitivity, use the normal v3 result and attach `experiment.kind: preconsolidation_sensitivity`, family/point/control IDs, exact generation recipe, parameters, counts, controlled/changed inputs and provenance. Every point runs the full transition and has independently verified input, intermediate and final roots. Earlier consolidation is fixture setup, not timed consolidation outside the transition epoch. Neither experiment is a benchmark of an implemented alternative Heze fork.
