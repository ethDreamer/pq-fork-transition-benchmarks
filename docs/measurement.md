# Cross-client measurement procedure

Read the selected benchmark's definition first. This procedure currently applies to the initial PQ-Orbit `upgrade_to_pq` suite.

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

## 2. Establish the input boundary

The input is after final Heze epoch processing and the slot increment, immediately before `upgrade_to_pq`. Do not process another epoch, slot, block, or registration request.

Decode a fresh input for each measured upgrade, outside the primary timer. The baseline uses a uniquely owned input with no retained shared snapshot and no migration-specific precomputation. Report any pre-existing client caches and how they are created. A separate optional variant may retain the snapshots/caches a normal client would hold; label that ownership policy and include any resulting copy-on-write work in the upgrade timer.

An input decoded from SSZ is not a cold machine: decoding touches memory and the OS may cache the file. Record whether pre-state tree hashes are explicitly warmed. Do not call a decoded input a cold CPU or cold disk test.

## 3. Time the complete upgrade

Start a monotonic wall-clock timer immediately before the upgrade and stop when the complete post-state is returned. Include all work required by the migration:

- Legacy-key derivation, reserved-key checks, and registration indexes.
- Consolidation resolution and balance/validator updates.
- Threshold application and full validator migration.
- Deposit and builder processing, state assembly, and PTC changes.
- Core/orbit selection and proposer lookahead initialization.
- Materialization of state mutations required by the upgrade, including any copying caused by the selected ownership policy.

Set-based lookups, cached filtered registrations, indexed deposit lookups, and reuse of immutable sampling inputs are permitted optimizations. Construct migration-specific caches inside the timer. Do not precompute keys or decisions while decoding the fixture and exclude that work from the result.

Include synchronous cleanup of consumed input fields and temporary indexes performed by the upgrade. For garbage-collected implementations, report GC policy and collections during measurement; disclose deferred reclamation rather than artificially forcing identical memory behavior across languages. Do not move mandatory state-construction work into an unreported later phase.

Phase timings and operation counts are useful diagnostics, but the complete upgrade timer is authoritative. Phase subtotals may omit intervening cleanup. Client implementations need not mirror the Python spec's inefficient data structures.

## 4. Report the surrounding costs separately

Measure and name these separately where supported:

- Input loading, decoding, validation, and optional cache warmup.
- Full post-state root computation.
- Client cache construction, identifying the actual caches built.
- Post-state validation and cleanup/destruction.

Validate the output root outside the primary timer. The reference Lighthouse experiment's small key/index caches are not equivalent to every production cache. Do not present the sum as full client readiness or full slot-boundary latency.

If an implementation defers work that another does eagerly, explain where it appears. Output-root timing can reveal deferred tree work; report it alongside upgrade time.

## 5. Repeat under controlled conditions

Use optimized production-like builds and record build flags, toolchain, thread count, and hardware. Run one benchmark workload at a time; do not overlap fixture generation, reference verification, or other benchmarks with measurements.

For the initial comparison, target at least 10 fresh-process, single-upgrade runs per primary fixture. Also collect at least 10 sequential upgrades in one process, decoding a fresh input each time. Keep the first run distinct and preserve every raw sample. These two modes expose process-start/allocator differences; do not combine them into one distribution. Smaller exploratory runs should be labeled smoke tests.

Report median and range for these modest samples. Do not label 10 runs a reliable p95 latency estimate. Repeating a fixture samples execution variability, not variation in proposer selection: that requires distinct, identified seed fixtures.

## 6. Measure memory honestly

Collect peak RSS in a fresh process for each single-upgrade trial. Report it as **whole-process peak RSS**, including input bytes, decoding, validation, state lifetimes, and caches. It is not migration-only memory. A lifetime high-water mark from a process containing many trials cannot provide independent per-trial peaks.

If measuring incremental upgrade memory, state the instrumentation and baseline separately. Do not subtract two process high-water marks and call the result exact peak upgrade allocation.

## Interpretation

Compare clients on identical fixture checksums, configuration, hardware where possible, and ownership/cache policies. Compare scenarios with phase costs and operation counts in view: consolidation changes candidate counts, placeholder-key derivation, sorting, and proposer sampling as well as balance transfers. The total-time difference between all-self and consolidation scenarios is not a pure measure of consolidation overhead.

These synthetic scenarios probe selected costs. They are neither operator-behavior forecasts nor a proof of the worst possible transition workload.
