# Reporting results

Submit raw per-run measurements plus a brief summary. Native runners can preserve their own output and provide a metadata file covering the fields below. Preparation-aware container adapters use [interface v2](container-interface.md), with client-defined preparation metadata and breakdowns. Existing baseline outputs follow [interface v1](container-interface-v1.md).

## Required identity and environment

| Field | Meaning |
| --- | --- |
| Benchmark release and ID | Measurement-protocol revision, fixture release, and version-specific benchmark directory |
| Fixture identity | Scenario/seed, `state.ssz` SHA-256, pre-state root |
| Specification | Full commit and configuration identity |
| Correctness | Expected post-state root, observed post-state root, verification outcome |
| Implementation | Client, full commit, integration patch checksum if applicable, local modifications |
| Build | Release/debug mode, compiler/runtime version, flags and allocator/GC settings |
| Machine | CPU model, core count, RAM, OS/architecture, VM/container if applicable |
| Concurrency | Configured worker/thread count and whether other workloads overlapped |
| State/preparation policy | Ownership, existing caches, advance preparation, input-availability assumptions, and reuse policy |
| Trial mode | Fresh-process single upgrade or repeated upgrades in one process |

Do not include credentials, user home paths, private hostnames, or unrelated machine details.

## Per-run measurements

Record a process/run identifier, iteration index, first-in-process flag, `upgrade_ms` for work remaining at the fork, and observed post-state root. Report preprocessing costs alongside these observations, with a client-defined breakdown and a clear explanation of whether costs are per-run, shared, incremental, or external. The main comparison is prepared execution with an advance-preparation cutoff before the final Heze block. Identify cold or deliberately incomplete-cache results as secondary experiments. There is no required list of preparation phases. Identify what was prepared, its input basis, reuse, and any final reconciliation; do not multiply a shared cost by the number of trials or count overlapping phases as a serial total.

Identify ordinary operational caches supplied at the input boundary and any precomputable work left inside the upgrade. Separately report additional PQ work requiring the final block or epoch results if it is performed outside `upgrade_to_pq`, including work added to epoch processing. Use client-defined metrics and explain scope and overlap; if this cost is unmeasured, say so rather than reporting zero or claiming the upgrade timing is the entire additional cost. The fixture starts after epoch processing and cannot itself measure that preceding work.

Include root computation, loading/decoding, validation, cache building, and cleanup timings when available, using explicit names and units. Record unsupported metrics as unavailable, not zero. Retained preparation memory and maintenance costs are useful when available, but a particular memory instrument or cache structure is not required.

For fresh processes, include `peak_process_rss_bytes` and its measurement method. For repeated trials, a process lifetime peak must be labeled as such. Include phase times and operation counts when available, with definitions. Particularly useful counts are registry size, registrations, accepted self registrations, applied consolidations, placeholder-key derivations, ranked candidates, and proposer sampling attempts.

Keep first-run samples visible. Distinguish fresh-process, repeated-process, and preparation reuse policies. Report sample count, median, minimum, and maximum where useful; include raw samples so other summaries can be computed. List any excluded runs and the reason rather than silently dropping slow ones.

## Comparison limits

Do not compare absolute client timings from different hardware as if they were controlled measurements. Preserve fixture/seed identity and preparation policy when aggregating results. Present advance preparation costs together with fork-time latency, and explain differences in when inputs are assumed available. Preparing from the final fixture is a useful experiment but is not by itself evidence that all that work can finish before the final Heze block on a live chain. Do not interpret differences between clients that include different amounts of precomputable work as inherent fork costs. A result using unverified expected roots is exploratory, not a verified benchmark result.

Link to the exact release and implementation revision. This makes the report useful even after the specification and benchmark evolve.
