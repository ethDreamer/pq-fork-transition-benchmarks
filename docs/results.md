# Reporting results: pre-epoch protocol v0.3.0

**[v0.3.1 fixtures](RELEASE-v0.3.1.md) supply verified A/B/C oracles; compatible client runners remain pending.** Historical after-epoch results follow [v0.2 reporting](results-v0.2.md). A v3 report must not reuse the old fixture boundary or imply that old images implement the new measurement.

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

## A/B/C implementation comparison

Use the [matrix contract](consolidation-experiments.md#primary-abc-comparison-matrix). All arms report the standard three-category timings for a complete epoch-plus-upgrade, with independently verified arm-specific output roots. C is a complete key-only variant, not a remainder-only checkpoint run.

Include `experiment.kind: abc_transition_comparison`, group ID, arm, implementation variant, exact variant/common-code revisions and output-oracle identity. B/C share a `matched_input_id`; record input checksums and equality/projection evidence when representations differ. Record recipe revision, preconsolidation parameters and counts, controlled/changed inputs, cache policy, hardware and execution order. Per-run pair IDs may associate sequential observations across arm files.

Compare B/C category-3 times for upgrade code differences; compare A/B for workload effects and A/C for the combined result. Also present each arm's category-2 and category-2-plus-3 measurements without subtracting ordinary epoch work. B/C category-2 runs use matched inputs and epoch rules. Preserve raw observations and signed deltas; do not infer active-transfer cost from the no-transfer B/C control. Report direct stage measurements from A separately where available.

Final roots do not need to match between A/B/C. Each must match its own expected result. This differs from the optional checkpoint diagnostic, whose full/remainder outputs must match. A [synthetic C metadata example](examples/abc-comparison-result.json) demonstrates the v3 envelope; its values and roots are placeholders, not observed results or a specified production alternative.

## Supporting diagnostics and sensitivity

Keep the [registration-stage diagnostic and standalone preconsolidation sensitivity](consolidation-experiments.md) distinct from the primary A/B/C comparison.

The diagnostic uses [registration-stage-diagnostic-v1.schema.json](../schemas/registration-stage-diagnostic-v1.schema.json). Preserve fixture/proposal identity, checkpoint verification, build/cache policy, setup effects and paired full/remainder timings. Its checkpoint-derived `remainder_ms` must not replace C's complete `upgrade_ms`. Both diagnostic final paths, unlike B/C, must match the same expected output. Report unavailable direct stage timing as null.

Standalone sensitivity uses the normal v3 result with `experiment.kind: preconsolidation_sensitivity`, family/point/control IDs, recipe, parameters, counts and provenance. Earlier modeled consolidation is fixture setup, not timed work outside the transition epoch. Neither sensitivity nor the matrix claims that operator behavior or a complete alternative Heze deployment has been reproduced.
