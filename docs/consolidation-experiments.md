# Registration-stage diagnostic and preconsolidation sensitivity

These are two separate, optional experiments alongside the primary v0.3.0 transition benchmark. They were specified after the v0.3.0 tag; pin the documentation commit as well as the protocol, fixture and implementation versions. This document defines the experiments, not generated fixtures or a completed client implementation.

Both concern the final Heze transition epoch and PQ upgrade. They do not benchmark earlier preregistration/request processing, historical consolidation execution, or ongoing consolidation after the transition. Preparation for the transition remains reported as category 1.

## 1. Diagnostic baseline: remove the registration-processing stage

The question is: **how much work does the full `process_validator_pq_registrations` stage contribute, compared with the remainder of this same upgrade?** This includes consolidation, sweep thresholds, credential conversion and effective-balance changes. It is not a comparison against an implemented alternative Heze fork.

Define the semantic split using the pinned proposal:

```text
U = Heze state after final epoch processing and the slot increment
X = state after process_validator_pq_registrations(U)
Y = remaining_upgrade(X)

full_upgrade(U) == remaining_upgrade(X)
```

`remaining_upgrade` performs every other operation of `upgrade_to_pq`, starting with validator conversion and ending with attesting-set/proposer initialization. It must skip the registration-processing stage, not run it again. It is an internal diagnostic entry point, not a new consensus transition.

### Exact removed functionality

The stage includes:

- Resolving valid source-to-target consolidations against the target's self-registration, PQ data and sweep threshold.
- Transferring balances, zeroing sources' balances/effective balances and setting source exit/withdrawable epochs.
- Tracking consolidation targets and applying their immediate effective-balance updates.
- Computing registered validators' sweep thresholds/maximum effective balances, converting withdrawal credentials, encoding thresholds, and capping effective balances.
- State/tree writes and cleanup attributable to those operations, including deferred work that a refactoring or serialization would otherwise hide.

Common PQ key derivation/reserved-key checks, the self-registration lookup needed for validator migration, full validator conversion, deposit/builder conversion and attesting/proposer initialization are not removed merely because the stage is skipped. A shared lookup may already exist or be reused across the stage boundary. Describe where its construction is charged; do not build it twice to manufacture stage overhead, or provide it free to only the diagnostic remainder.

This is a semantic boundary, not a requirement to implement literal Python passes or undo valid caching/fusion. If direct stage timing cannot be separated without changing the optimized implementation, mark it unavailable and describe the refactoring used for the diagnostic.

### Construction, timing and validation

1. Start from the same identified pre-epoch fixture and run its pinned Heze epoch transition and slot increment to obtain `U`. The ordinary full run retains the normal three-category accounting.
2. Run a correctness/reference execution of the exact registration-processing stage to derive checkpoint `X` from `U`. Do not invent an earlier Heze consolidation history or alter the population to create this checkpoint. Record the checkpoint root and derivation; if serialized, record its SSZ checksum. A separate pinned-spec reference must validate the logical checkpoint and final output. It may be generated locally; distributing another large checkpoint archive is not required.
3. Measure the full upgrade from a restored `U`, and measure only `remaining_upgrade` from a restored `X`. Use matched hardware/build/cache policy, preserve raw paired observations and alternate execution order where practical. Every run must start from the correct logical input. Setup/decoding/reference execution/checkpoint restoration costs are separately reported.
4. Observe both final roots and require that they equal the same independently verified expected PQ root. Compare complete post-state SSZ in correctness tests, especially the small cases. The checkpoint is diagnostic-only and must never be accepted as a primary pre-epoch fixture.
5. Where feasible, instrument the stage inside the full run. Keep that duration within the full `upgrade_ms`; do not add it again. Report the remainder-only measurement as `remainder_ms`, not as a replacement primary `upgrade_ms`.

The checkpoint's preparation cost is **diagnostic setup**, not category-1 preprocessing. It uses the final epoch state and executes the very work under investigation. Moving it outside the diagnostic timer is not evidence that the same transformation was available before the last block.

Checkpoint restoration can change allocation, copy-on-write sharing, tree warmth, deferred mutations, garbage collection and cleanup relative to the full run. Document these differences and compare against an in-process continuation where feasible. Keep root computation outside timing and account for any warmth it introduces. Do not silently serialize/hash dirty trees in checkpoint setup and then claim their removed cost was only direct stage work.

`full_upgrade_ms - remainder_ms` is a diagnostic paired difference, not automatically an exact stage cost. Preserve negative/noisy differences rather than clipping them. Direct in-situ stage timing, checkpoint effects, and the paired difference should be interpreted together. Neither the checkpoint nor the delta establishes the performance of an alternative Heze implementation.

### Reporting and optional command

A client may expose:

```text
diagnose-registration-stage --fixture /fixtures --runs N --cache-policy POLICY --output /results/diagnostic.json
```

This optional command takes the same **pre-epoch** fixture as the primary runner, derives its diagnostic checkpoint, and emits a separate [diagnostic result](../schemas/registration-stage-diagnostic-v1.schema.json). Document support and fail clearly if unsupported. No change to the primary `run` command is required. Other native harnesses may produce the same report without this command.

The diagnostic report records:

- `experiment: registration_stage_diagnostic`, report version, benchmark ID and contract revision.
- Original fixture checksum, proposal pin, `U` root, expected checkpoint root, expected final root, and reference-verification evidence.
- Build/environment/preparation policy and checkpoint setup, restoration and cache/ownership accounting.
- Per pair: `full_upgrade_ms`, `remainder_ms`, nullable `registration_stage_ms`, actually observed checkpoint/full/remainder roots, and timing notes.

Null stage timing means unavailable, not zero. Pair IDs associate the two measured paths; they do not imply running them concurrently. Keep paired raw observations rather than subtracting unrelated medians. An [illustrative report](examples/registration-stage-diagnostic.json) demonstrates the envelope with synthetic values only.

## 2. Separate experiment: preconsolidation sensitivity

The question is: **how does the workload entering the transition affect its runtime if some consolidation has already occurred?** Run the complete, unmodified pinned epoch-plus-upgrade algorithm for every point. Do not use the diagnostic remainder-only entry point for this experiment.

Construct a versioned family of pre-epoch fixtures with a declared synthetic preconsolidation recipe and a zero-additional-preconsolidation control. Vary stated parameters such as the fraction of selected sources already consolidated and the source-to-target fan-in. Record how many valid fork-time consolidations remain, rather than assuming that a percentage determines the full workload.

This is workload sensitivity, not a forecast of Heze adoption or an assertion about a finalized alternative Heze design. The generator must specify the exact balance, effective-balance, eligibility/exit, registration and queue transformations and their ordering. Apply the declared recipe to an earlier staging state, then construct and verify the pre-epoch checkpoint through the pinned pipeline. Do not move a post-upgrade/checkpoint state backwards across epoch processing or silently discard historical validator records.

Hold the source snapshot, historical registry size, slot/configuration, seed variant and unrelated inputs constant within a family unless a change is an explicit experimental variable. Validator indices remain stable. Report necessary changes to balances, statuses, registrations and queues rather than claiming byte-identical controls. Vary independent selection seeds as separately identified replicates, not as an accidental confounder.

For each point, report at least the historical registry size, preconsolidated source count, target count/fan-in, total stake and its treatment, active/eligible counts, self/non-self registration counts, remaining valid fork-time consolidations, and resulting candidate/effective-balance statistics. Explain departures from stake preservation or comparable eligibility. State generation and the modeled earlier consolidation work are outside the measured transition.

Each new fixture needs its own checksum and independently verified input, post-epoch/pre-upgrade and final roots. Reuse the standard three-category result format and add:

```json
{
  "experiment": {
    "kind": "preconsolidation_sensitivity",
    "family_id": "client-independent-versioned-family",
    "point_id": "declared-sensitivity-point",
    "control_fixture_sha256": "<full checksum of the zero-additional-preconsolidation control>",
    "recipe_revision": "<exact generation recipe revision>",
    "parameters": {},
    "counts": {},
    "controlled_inputs": {},
    "changed_inputs": {},
    "notes": "Synthetic workload experiment; not an implemented alternative Heze design."
  }
}
```

The v3 schema permits this client-independent experiment metadata as additional fields. Preserve the full primary timers and all provenance; do not place the already-performed consolidation execution time into category 1 or 2 as though it ran during this transition.

Interpret sensitivity using phase counts as well as times. Historical registry scans and validator conversion remain even when fewer validators are active. Candidate sorting, proposer rejection sampling, registration processing and remaining fork-time transfers may change. These effects can make total runtime fall while some individual operations rise. A sensitivity delta is not direct registration-stage overhead and must be reported separately from experiment 1.
