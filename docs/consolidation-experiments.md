# A/B/C implementation comparison and supporting experiments

The primary comparison below runs two complete upgrade implementations. The checkpoint-based stage diagnostic is secondary and must not replace it. These extensions were specified after the v0.3.0 tag; pin the documentation commit as well as the protocol, fixture and implementation versions. This document defines the experiments. The [v0.3.1 release](RELEASE-v0.3.1.md) supplies verified fixtures and executable reference variants; client benchmark implementations remain separate work.

All comparisons concern the final Heze transition epoch and PQ upgrade. They do not benchmark earlier preregistration/request processing, historical consolidation execution, or ongoing consolidation after the transition. Preparation for the transition remains reported as category 1.

## Primary A/B/C comparison matrix

For each controlled workload group, run:

| Arm | Complete upgrade implementation | Incoming pre-epoch state |
| --- | --- | --- |
| **A** | Full PQ-Orbit consolidation/threshold implementation | Selected consolidations remain pending for the fork. |
| **B** | The same full implementation as A | Selected consolidations have already been applied by the declared fixture recipe; no fork-time consolidation requests remain in this B/C control. Valid ordinary self-registrations remain. |
| **C** | Key-only baseline, without fork-time consolidation/threshold machinery | **The same logical pre-epoch input as B**, with equivalent operational-cache and preparation conditions. |

All three execute the complete final Heze epoch transition and then their complete upgrade from the normal pre-epoch boundary. C is not the common remainder restored from a post-registration-processing checkpoint. Each reports all three categories. Keep ordinary epoch processing included in category 2.

### What the differences mean

- **B versus C:** isolates implementation differences on a fixed incoming workload. Use category-3 timings to compare upgrade code. Category-2 timings provide a control because B/C use the same logical state, Heze epoch rules and configuration; do not attribute unexplained epoch variability to upgrade code.
- **A versus B:** measures the effect of doing the selected consolidations before the transition, with the full implementation held fixed. This includes changes to registration work, balances, candidate sets and downstream selection. It is not a direct measurement of the consolidation loop.
- **A versus C:** measures the combined implementation-and-input difference between the two approaches for this declared workload. It is not pure code overhead or a forecast of actual earlier operator behavior.

Use matched raw observations, documented execution order, hardware/build settings, allocation/ownership policy and preparation assumptions. Alternate arms sequentially where practical; do not run them concurrently. Preserve signed paired differences and their scope. Category-2-plus-3 sums compare the measured pre-epoch-to-upgrade-return interval, not full slot latency.

B/C has no pending transfers, so it measures the extra machinery under that condition, including any threshold/credential processing still performed by B. To understand the direct cost of executing transfers in A, instrument A's registration-processing work where feasible. Do not interpret B-C as the cost of applying A's transfers.

### Complete baseline implementation and registration compatibility

Use the existing key-only registration/migration semantics as the baseline reference: [PQ spec ba67f6b06e2bfd082f0b70688c47b55c01b75a63](https://github.com/ethereum/consensus-specs/blob/ba67f6b06e2bfd082f0b70688c47b55c01b75a63/specs/_features/pq/fork.md). Its Heze registration contains `validator_index` and `pq_data`, with uniqueness checks, and the upgrade proceeds directly to validator conversion. The baseline omits the full `process_validator_pq_registrations` functionality: consolidation resolution/transfers/exits, target balance updates, sweep-threshold application, credential conversion and effective-balance capping from that stage.

Preserve common PQ-Orbit validator/key migration, builder/deposit conversion, attesting-set/proposer initialization and configuration. Do not substitute the entire PQ-Gasper fork, which changes unrelated behavior. A release must pin the executable baseline definition/adapter and reference implementation, including any shared helper or representation adjustments; a branch name or an unexplained deletion is not sufficient. This contract defines the comparison scope, not a complete alternative Heze deployment.

B and C require valid key-only registrations with distinct PQ keys. Extra target/threshold fields in a shared envelope may be ignored by C only when that projection is valid. Potuz-style A-to-target entries contain the target's PQ data: stripping their fields and treating them as independent registrations can create duplicate keys and is not a valid C input. Do not silently reinterpret consolidation-only sources as independently registered, or invent a new source-exit rule and call it the key-only proposal. A may therefore be a valid full-only workload.

### Matched inputs and independent outputs

Use the same SSZ bytes for B/C where a documented input adapter permits it. Otherwise provide lossless schema-specific encodings of the same logical Heze state, with independently verified projection/equality evidence. The common logical balances, effective balances, credentials, validator statuses, keys, registrations, queues and selection inputs must match before epoch processing and at upgrade entry; only unsupported extra fields may be projected away. Record both byte identities and the exact projection. Keep conversion/reconstruction setup explicit and exclude any actual transition work from that setup.

Use variant-specific expected outputs and independent reference verification. B and C need not have identical final roots or states: B still applies its additional processing. Never force output equality by pre-applying B's stage to C's input. Each arm must verify its own input, post-epoch/pre-upgrade and final roots. If the same `state.ssz` is shared, publish variant-specific manifests/expected-root metadata rather than overwriting an immutable fixture's expected root. Record a shared input identity separately from each output oracle.

For the simplest no-consolidation control, A is unnecessary: run B/C on the same ordinary self-registration workload without adding synthetic preconsolidation. For additional groups, vary preconsolidation amount/fan-in according to the sensitivity recipe below while keeping the B/C input matched within every group. A retains the selected transfers that the corresponding B/C recipe has already applied. Partial-preconsolidation workloads with pending fork transfers may be run as full-only sensitivity points, but are not eligible for C without a separately specified valid mapping.

### Reporting the matrix

Use standard v3 timing results for every arm and add an `experiment` object with:

- `kind: abc_transition_comparison`, `group_id`, and `arm: A`, `B`, or `C`.
- `implementation_variant: full` or `key_only`, exact common-code and variant-definition revisions, and the baseline reference pin for C.
- `matched_input_id` shared by B/C, their input checksums and any projection/equality evidence.
- Source/control identities, preconsolidation recipe revision, parameters, changed fields and workload counts.
- Links/identities for each arm's independent expected-root evidence, and execution-order/pairing metadata for raw runs.

The existing v3 schema permits this metadata as additional fields; no primary timer is renamed. Keep every arm's actual expected-root manifest and verified observations. Do not advertise a fully pinned A/B/C fixture release until both variant definitions and all required input mappings/oracles are supplied.

## Secondary diagnostic: isolate the registration-processing stage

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

## Preconsolidation sensitivity and matrix input construction

The question is: **how does the workload entering the transition affect its runtime if some consolidation has already occurred?** Standalone full-only sensitivity points run the complete pinned epoch-plus-upgrade algorithm. For the primary matrix, use the recipe to construct A and the shared B/C input and run both complete variants as specified above. Do not use the diagnostic remainder-only entry point for either experiment.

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

Interpret sensitivity using phase counts as well as times. Historical registry scans and validator conversion remain even when fewer validators are active. Candidate sorting, proposer rejection sampling, registration processing and remaining fork-time transfers may change. These effects can make total runtime fall while some individual operations rise. A sensitivity delta is not direct registration-stage overhead and must be reported separately from the checkpoint-based stage diagnostic and from the B/C code comparison.
