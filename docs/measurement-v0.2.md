# Cross-client measurement procedure

Read the selected benchmark's definition first. Measurement protocol v0.2.0 permits client-defined advance preparation and uses the unchanged v0.1.0 PQ-Orbit fixtures. The original v0.1.0 procedure remains available at its Git tag. When using the cutoff clarification on `main`, record the exact documentation commit alongside the protocol and fixture versions.

The primary question is the additional fork-transition work, beyond ordinary epoch processing, that cannot be completed before the final Heze block. Prepared execution is the main comparison; unprepared and deliberately incomplete-cache runs are secondary experiments. Clients may choose the preprocessing, caching, indexing, and background work they expect to use in practice. Report that work separately from the work remaining at the fork. This specification does not prescribe cache contents, preparation algorithms, internal phases, or a particular state representation.

## Three measurement categories

Report these categories separately. They specify accounting boundaries, not client algorithms or mandatory internal phases.

| Category | Scope | Reporting field |
| --- | --- | --- |
| **1. Preprocessing** | Work that can complete before the final Heze block, including advance cache construction and maintenance. State which existing operational caches are reused. | `preprocessing` |
| **2. Additional pre-upgrade work** | Additional PQ work that must wait for the final Heze block or its resulting epoch processing and runs before `upgrade_to_pq()`. Exclude ordinary existing block/epoch processing. | `pre_upgrade` |
| **3. Upgrade work** | All work executed in `upgrade_to_pq()` with the declared prepared input, including final checks, remaining cache misses, state changes and construction. | Per-run `upgrade_ms` |

Category 1 is earlier preparation; categories 2 and 3 describe the additional work remaining after the final block becomes available. Category 2 includes additional work performed while processing that block or the final epoch, not only work after the block-processing function returns. Ordinary existing epoch processing is outside all fork-specific cost totals.

Classify actual work by when it runs and what inputs it requires. If an implementation defers otherwise precomputable work until category 2 or 3, include that actual cost where it runs and identify it as deferred precomputable work, rather than calling it inherently dependent on the final block. Never remove real work from the timer just because another implementation could prepare it earlier.

The existing fixtures directly measure category 3. Category 1 can be modeled from the fixture with an input-availability explanation. Category 2 needs separate instrumentation or an additional experiment because the fixture already includes completed epoch processing. Report it as unmeasured if necessary; the fixture boundary is not evidence that its cost is zero. Report the three categories even when a category is unmeasured or not applicable, following the [reporting format](results-v0.2.md#three-category-reporting-format).

## 1. Verify the inputs

Download a tagged release's fixture archive and verify its archive checksum. After extraction, verify the uncompressed `state.ssz` SHA-256 and size against `manifest.json`. Use that fixture's exact pinned Heze schema and the supplied configuration/presets; a client's default network configuration is not sufficient.

Run the small correctness cases before large scenarios. Compare the full post-state root with each manifest's independently verified expected root. A mismatch invalidates the timing result until resolved. If debugging the implementation, full output SSZ comparisons can locate a mismatch.

The repository includes a standard-library Python helper for checking the extracted file's identity:

```sh
python3 tools/verify_fixture.py /path/to/extracted/fixture \
  --spec b9bcbcc1829e2e674492847542f7e61049f62678
```

Use the specification commit of the release you selected. This helper checks the file size, SHA-256, manifest version, and presence of an expected root. It does not implement SSZ decoding, compute state roots, or independently validate the reference evidence; those checks still belong to the reference/client workflow.

Validate the pre-state root outside the timing experiment, or account for the tree caches that validation warms. Never silently hash only one client's input immediately before its timed upgrade.

## 2. Declare preparation and establish the input boundary

The input is after final Heze epoch processing and the slot increment, immediately before `upgrade_to_pq`. Do not process another epoch, slot, block, or registration request.

The advance-preparation cutoff is **before the final Heze block**, not merely before `upgrade_to_pq` starts. For the main comparison, make ordinary operational caches available and prepare work whose inputs permit it before that cutoff. This does not prescribe which caches a client implements or require every possible optimization. Explain precomputable work left in the measured path; a measured implementation cost is not proof that the cost is inherently unavoidable.

Distinguish earlier preparation, ordinary existing client work, and additional fork-specific work that depends on the final block or its resulting epoch transition. Moving the last category into epoch processing does not make it earlier preparation. Report that additional cost separately from ordinary epoch processing and from the upgrade timer, with the client's own breakdown. It may be measured in a separate experiment: the released fixture cannot measure work already performed to construct it. If it is not measured, identify the gap explicitly; do not claim that `upgrade_ms` alone captures all additional work after the cutoff.

Each measured upgrade must start from the logical state in the selected fixture. Clients may decode, restore, clone, or retain state using their normal representation, and may retain prepared data across iterations. Explain the ownership policy and how the original input is restored. Count any copying or reconciliation actually needed at the fork in fork-time work.

For a prepared run, describe:

- What was done ahead of time, including reused operational caches.
- How long the preprocessing took, using the client's own breakdown. Say which costs were measured together, accumulated over time, or overlapped other work.
- What inputs it used and whether the work can complete before the final Heze block; distinguish that from additional work requiring the block or final epoch results.
- What is reused across trials, what is rebuilt, and how changes, cache misses, or invalidation are handled.

These can be explained in a short report with client-specific metrics; no fixed list of preparation phases is required. If preparation is a single timed operation, reporting its total wall time is useful. If it is incremental/background work, report the measured costs and measurement window without inventing a misleading single duration. Distinguish existing routine client work from additional work introduced for this fork. Retained memory and maintenance costs are useful when available, but no particular instrumentation is mandated.

The released fixtures are final pre-upgrade snapshots. They can be used to prototype preparation, provided that is disclosed. Preparing from the exact final snapshot alone does not demonstrate that all of the same work could finish before the final Heze block on a changing chain. Pubkey-only derivations, for example, can be prepared as keys become known; the fixture being a final snapshot does not make final balance or registration decisions available earlier. Explain availability assumptions and any final updates that a production implementation would need; a separate earlier-state replay is welcome, not a prerequisite for submitting an exploratory result.

An unprepared run remains a useful optional baseline. Deliberately excluding known keys or withholding maintainable caches is likewise a secondary cache-miss experiment; label it separately from the main prepared comparison. The published Lighthouse v0.1.0 runner offers `cold` (fresh decode, uniquely owned input, no migration preparation) and `tree-warm` (explicit pre-state hashing only). Those are two reference policies, not the complete set of permitted client strategies. Neither published mode performs advance migration preparation.

An input decoded from SSZ is not a cold machine: decoding touches memory and the OS may cache the file. Record whether pre-state tree hashes are explicitly warmed. Do not call a decoded input a cold CPU or cold disk test.

## 3. Time category 3: the upgrade

Start a monotonic wall-clock timer when the residual upgrade begins and stop when the complete post-state is returned. Report this as `upgrade_ms`. Include everything still necessary with the declared prepared state, including final validity checks, changed-input reconciliation, cache misses, and dependent work. Depending on the client's preparation, this may include:

- Legacy-key derivation, reserved-key checks, and registration indexes.
- Consolidation resolution and balance/validator updates.
- Threshold application and full validator migration.
- Deposit and builder processing, state assembly, and PTC changes.
- Core/orbit selection and proposer lookahead initialization.
- Materialization of state mutations required by the upgrade, including any copying caused by the selected ownership policy.

Any of these operations may be moved into earlier preparation where its inputs permit completion before the final Heze block. Report its preparation cost and assumptions rather than counting it again in `upgrade_ms`. Work remaining when the upgrade starts belongs in `upgrade_ms`. Additional last-block-dependent work already performed during final-block or epoch processing belongs in a separately reported cost, not an unreported exclusion or a claim of earlier preparation. If preparation is fused with decoding or normal client processing, explain that accounting rather than requiring an artificial implementation split.

Include synchronous cleanup of consumed input fields and temporary indexes performed by the upgrade. For garbage-collected implementations, report GC policy and collections during measurement; disclose deferred reclamation rather than artificially forcing identical memory behavior across languages. Do not move mandatory state-construction work into an unreported later phase.

Phase timings and operation counts are useful diagnostics, but the complete measured upgrade interval is authoritative for `upgrade_ms`. Clients may choose their own breakdown; phase names need not match the reference implementation. Report earlier preparation, residual upgrade time, and any additional last-block-dependent work outside the upgrade together. Keep ordinary epoch processing outside the fork-specific totals. Do not silently omit work, or double-count overlapping phases as a serial total.

## 4. Report the surrounding costs separately

Measure and name these separately where supported:

- Shared fixture loading, decoding, validation, and client preparation, identifying any overlap.
- Full post-state root computation.
- Client cache construction, identifying the actual caches built.
- Post-state validation and cleanup/destruction.

Validate the output root outside the primary timer. The reference Lighthouse experiment's small key/index caches are not equivalent to every production cache. Do not present the sum as full client readiness or full slot-boundary latency.

If an implementation performs work earlier or later than another, explain where it appears. Output-root timing can reveal deferred tree work; report it alongside upgrade time. Generating the shared benchmark fixture is not client preprocessing and is outside both preparation and fork-time measurements.

## 5. Repeat under controlled conditions

Use optimized production-like builds and record build flags, toolchain, thread count, and hardware. Run one benchmark workload at a time; do not overlap fixture generation, reference verification, or other benchmarks with measurements.

For the reference baseline, target at least 10 fresh-process, single-upgrade runs and 10 sequential runs with fresh decoding. Prepared implementations may choose a trial structure that reflects their intended reuse. Explain whether preparation runs once per trial, once per process, or is reused from an earlier stage; resetting a cache is not mandatory. Keep first/subsequent samples and different reuse policies distinguishable, and preserve raw measurements. Smaller exploratory runs should be labeled smoke tests.

Report median and range for these modest samples. Do not label 10 runs a reliable p95 latency estimate. Repeating a fixture samples execution variability, not variation in proposer selection: that requires distinct, identified seed fixtures.

## 6. Measure memory honestly

When reporting peak RSS, identify its process lifetime and whether it includes preprocessing, retained caches, input bytes, decoding, validation, and post-processing. A fresh process per observation makes those peaks easier to interpret; prepared implementations may retain state if that is their declared policy. A lifetime high-water mark from a process containing many trials is not an independent per-trial peak. If preparation happens in another process, report its memory separately when available.

If measuring incremental upgrade memory, state the instrumentation and baseline separately. Do not subtract two process high-water marks and call the result exact peak upgrade allocation.

## Interpretation

Compare clients on identical fixture checksums and configuration, with hardware, preparation strategy, input-availability assumptions, and reuse policy visible. Different strategies are welcome; their preparation and fork-time costs must be presented together so a prepared result is not mistaken for an unprepared total. Compare scenarios with phase costs and operation counts in view: consolidation changes candidate counts, placeholder-key derivation, sorting, and proposer sampling as well as balance transfers. The total-time difference between all-self and consolidation scenarios is not a pure measure of consolidation overhead.

These synthetic scenarios probe selected costs. They are neither operator-behavior forecasts nor a proof of the worst possible transition workload.
