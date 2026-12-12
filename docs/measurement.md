# Measurement protocol v0.3.0: start before epoch processing

**Pre-epoch fixtures and A/B/C reference variants are supplied in [v0.3.1](RELEASE-v0.3.1.md); a compatible [Lighthouse v0.3.1 image](../clients/lighthouse/DOCKER.md) is published.** Existing v0.1.0 fixtures and Lighthouse v0.2.0 images use the [previous after-epoch procedure](measurement-v0.2.md) and must not be relabeled or run under this boundary.

## Three measurement categories

| Category | Scope | Reporting field |
| --- | --- | --- |
| **1. Before the last Heze block** | Preparation that can finish before that block, including reusable keys, indexes and caches. | `preprocessing` |
| **2. After the last Heze block, before the upgrade** | All work from the supplied pre-epoch snapshot to the upgrade: the complete final Heze epoch processing, slot increment, cache maintenance, and other necessary preparation of the upgrade input. | Per-run `pre_upgrade` |
| **3. Upgrade** | All work in `upgrade_to_pq()` with the resulting state and prepared caches. | Per-run `upgrade_ms` |

**Category 2 includes ordinary epoch processing. Do not subtract a baseline or try to isolate only additional PQ work.** Clients remain free to describe their own internal breakdowns; no cache inventory or phase implementation is prescribed.

The main comparison is prepared execution. Make ordinary operational caches available as in a running client, and perform bulk work that can complete before the final block in category 1. If precomputable work remains in category 2 or 3, count it where it actually runs and explain that it was deferred. Cold runs and deliberately incomplete caches remain secondary experiments.

## Exact input boundary

For PQ fork epoch `E` and configured `SLOTS_PER_EPOCH = S`, the supplied state has `slot = E * S - 1` and uses the pinned **Heze** SSZ schema and fork version.

The final Heze block, if present, has already been processed. The final slot's `process_slot(state)` has also completed. The snapshot is taken **immediately before `heze.process_epoch(state)`**, before the slot increment and before the PQ upgrade. This is the point inside the pinned `process_slots` sequence between `process_slot` and `process_epoch`.

A runner must not replay the block or call `process_slot` again. Starting from the snapshot, it performs exactly one Heze epoch transition, increments the slot once to `E * S`, and applies `upgrade_to_pq` once. Do not process a post-fork block, another epoch, or another slot. Equivalent client implementations are allowed, but must preserve this ordering and all intermediate state semantics.

This snapshot exercises the epoch-processing portion of category 2. It does **not** replay work during the already-processed final block or `process_slot`. If a client's strategy requires additional cache work there, report that earlier category-2 segment separately with its scope; if unmeasured, say so. Do not claim the snapshot covers the entire final-block-to-upgrade interval. The reference run's scope is `pre_epoch_snapshot_to_upgrade`.

## Fixture preparation and correctness

Use the [new benchmark definition](../benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/README.md), format-v2 manifest and exact pinned spec/configuration. Check archive and SSZ checksums. Validate independently calculated roots for:

1. The pre-epoch input.
2. The Heze state **after epoch processing and the slot increment, immediately before the upgrade**.
3. The final PQ state returned by the upgrade.

The fixture generator must seed registrations and other scenario data before the checkpointed epoch transition, then execute that transition using the pinned Heze rules. Do not reverse an after-epoch state by decrementing its slot, transplant old expected roots, or seed new registrations between epoch processing and upgrade. Existing after-epoch fixtures are insufficient to reconstruct balances, pending queues, rewards, or registry changes that epoch processing consumed.

Verify the intermediate root in a separate correctness execution, or outside the measured intervals with the resulting cache/ownership effects disclosed. Do not insert an unreported clone into the upgrade path or silently warm only one implementation's trees. Every measured iteration must calculate and verify its final post-state root outside the primary timers.

## Preparation and restoration

Each trial begins from the same logical pre-epoch fixture. Explain how it is restored and what operational caches are supplied. Loading, SSZ decoding, file verification and ordinary-cache reconstruction for the harness are separately reported setup, not category 1 or 2 work. Any real transition-time copying or reconciliation belongs in the relevant measured interval.

Category 1 reports work that can complete before the last Heze block. The supplied snapshot is later than that cutoff: using it for preparation is a simulation, not evidence of prior availability. Explain inputs and dependencies. Final balance, registration, or registry-membership decisions must not be silently treated as known earlier. Earlier-state evidence or replay is welcome but a particular preparation algorithm is not mandatory.

Retain prepared data across trials only under a documented reuse policy. Cache mutations made by one epoch/upgrade may reflect future state relative to the next trial's restored input. Reset, restore or reconcile them appropriately, count any work needed in a real transition, and label secondary reuse experiments. Fresh-process observations and repetitions within a process remain separate.

## Timing categories 2 and 3

After setup and declared category-1 preparation, start category 2 before any remaining state-dependent preparation of the supplied snapshot. Keep the timer running through all Heze epoch processing, cache maintenance, the single slot increment and the handoff to the upgrade. Stop it immediately before `upgrade_to_pq`. Report its wall time as per-run `pre_upgrade.duration_ms`, with `status: measured` and `scope: pre_epoch_snapshot_to_upgrade`.

Start category 3 at entry to the residual upgrade and stop when its complete post-state is returned. Report `upgrade_ms`. Include all remaining checks, cache misses, allocations, state changes, and synchronous cleanup. No work may disappear between the timers. If client code fuses operations, instrument equivalent semantic boundaries and describe how they were identified.

Optional phase timings, including the time specifically inside `process_epoch`, are welcome. They are diagnostics, not a required implementation structure. Do not add a phase to an enclosing total twice. For sequential observations with these scopes, `pre_upgrade.duration_ms + upgrade_ms` is the measured **pre-epoch-snapshot-to-upgrade-return** duration, excluding the separately reported costs below. It is not full slot latency or a comparison against today's ordinary epoch time.

## Surrounding costs and memory

Report output-root computation, validation, post-upgrade caches, cleanup, and any deferred tree work separately. A hash performed outside the timer can still contain necessary work; these timings must accompany transition results. Identify pre-state hash warmth, state ownership/sharing, allocator/GC behavior and threading. Do not claim full client readiness from the upgrade return alone.

Whole-process peak RSS includes setup, decoded state, preparation, epoch processing, upgrade and verification. It is not incremental transition allocation. Report retained cache memory or incremental memory when available with a clear measurement method; do not subtract process high-water marks and call that exact allocation.

## Repetitions and comparison

Use optimized builds and record exact source, toolchain, image digest, hardware, limits, fixture and configuration. Run workloads sequentially without concurrent builds or fixture generation. Prefer at least ten fresh-process transitions; repeated transitions in one process are a separate reuse experiment. Preserve raw samples and report median/range. Ten trials do not establish a reliable p95.

Compare clients on identical inputs, hardware and reporting scopes. Explain which work each client assigns to each category and which inputs it assumes available early. These synthetic scenarios and seeds probe selected costs; they are not a proof of worst-case behavior. Follow the [reporting format](results.md) and [container interface v3](container-interface.md).

## Consolidation comparisons

The primary experiment is the [A/B/C matrix](consolidation-experiments.md#primary-abc-comparison-matrix), comparing complete upgrades:

| Arm | Implementation | Input |
| --- | --- | --- |
| A | Full consolidation/threshold machinery | Selected consolidations pending |
| B | Same full implementation | Selected consolidations already applied; valid key-only registrations and no remaining fork transfers in the control |
| C | Complete key-only baseline | Same logical input as B |

**B/C isolates implementation differences on a fixed workload. A/B measures the effect of earlier consolidation with the implementation fixed. A/C combines both.** B/C output roots may differ; independently verify each variant. Do not supply C with the output of B's registration stage or require output equality. Match common epoch rules, configuration, preparation and incoming state; document any representation projection.

Actual transfer costs in A still require phase instrumentation where feasible: the no-transfer B/C difference does not measure them. The checkpoint-based registration-stage diagnostic remains optional secondary evidence, not the primary implementation baseline. Preconsolidation sensitivity supplies controlled workloads and can also be run full-only; it must not be confused with pure code overhead.

All work remains scoped to the transition epoch and upgrade, with category-1 preparation separately reported. Earlier request handling and historical consolidation execution are outside that timing scope. Use the pinned variant definitions, fixture identities and output oracles from the [fixture release](fixtures.md) when publishing results.
