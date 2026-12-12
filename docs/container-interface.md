# Client-neutral container interface, version 3

**The [v0.3.1 fixture release](RELEASE-v0.3.1.md) supplies compatible inputs and reference variants; the [Lighthouse v0.3.1 image](../clients/lighthouse/DOCKER.md) implements this interface.** V3 changes the input boundary and category-2 meaning. It requires new pre-epoch fixtures and compatible implementations. Existing images and v0.1.0 fixtures remain on [interface v2](container-interface-v2.md) or [v1](container-interface-v1.md); do not relabel them.

## Invocation

```text
run --fixture /fixtures --runs N --cache-policy POLICY --output /results/result.json
```

The arguments retain their meanings: fixture directory, positive transition count, advertised client-defined preparation policy, and result path. Unsupported inputs or policies fail rather than falling back. Fixtures are read-only, results writable; support numeric UID/GID and execution without runtime networking. Additional preparation options/mounts are allowed when documented. No universal cache file or preparation command is required.

Advertise OCI label `org.ethereum.pq-benchmark.interface.version="3"` and the supported benchmark/spec identities. Record source revisions, compiler/build settings and image digest. Each transition starts from the same logical pre-epoch state with documented cache restoration/reuse.

## State and timing boundary

The format-v2 manifest must identify `boundary_id: before_heze_epoch_processing`, `process_slot_completed: true`, the input slot and PQ epoch. With `SLOTS_PER_EPOCH = S` and fork epoch `E`, verify input `slot == E*S - 1` and pinned Heze schema/version. Reject old after-epoch inputs even if their scenario names match.

Run the exact pinned Heze `process_epoch`, increment the slot once, then run `upgrade_to_pq`. Do not run `process_slot` again, replay the final block or execute a post-fork block. Instrument:

1. `preprocessing`: work that can complete before the last Heze block.
2. Per-row `pre_upgrade`: full wall time from the supplied pre-epoch snapshot through all epoch processing and remaining preparation up to upgrade entry. Includes ordinary epoch processing.
3. Per-row `upgrade_ms`: wall time inside the upgrade.

Do not put real transition work into untimed setup. Earlier ordinary-cache reconstruction from SSZ is setup; final updates needed while advancing this state are timed. Explain preparation inputs and any work before the snapshot that this runner does not measure. See the [measurement procedure](measurement.md).

## JSON and correctness

Use [runner-result-v3.schema.json](../schemas/runner-result-v3.schema.json) and the [reporting conventions](results.md). Category 1 may be shared or per-row; category 2 is a measured interval for every row. Keep internal breakdowns client-defined. Result identity includes the input manifest, benchmark ID, versions, build and cache policy.

Check input checksums and schema/configuration. Independently verify the intermediate Heze root after epoch processing and slot increment, and calculate/check the post-PQ root for every measured transition. Intermediate validation may be in a separate correctness execution to avoid warming or cloning the measured state; report the validation scope. Schema validation does not itself prove roots, slot relationships or configuration correctness.

Exit zero only after every requested transition succeeds and its actual post-root matches. Fail on bad checksum, unsupported spec/boundary, wrong slot/configuration, intermediate/final root mismatch, invalid arguments or unsupported policy. Do not leave a new successful-looking result file on failure. Use new output paths for each invocation.

## Conformance

Before publication, run the new release's small cases, the full epoch-to-PQ path, cache maintenance/reuse checks and failure cases. Check both intermediate and final roots, result schema, requested row count, contiguous iteration indices and first/repeated labels. Test rejection of old after-epoch manifests. Validate native architectures before presenting performance; identify emulation and VM environments.

New fixtures are supplied by v0.3.1. The Lighthouse v0.3.1 image passed this conformance suite natively on linux/amd64 and linux/arm64 before publication ([evidence](../clients/lighthouse/published-images-v0.3.1.json)). Existing fixture checksums and image tags remain immutable.

## Optional registration-stage diagnostic

An adapter may implement `diagnose-registration-stage --fixture /fixtures --runs N --cache-policy POLICY --output /results/diagnostic.json` as specified in [the experiment contract](consolidation-experiments.md). It starts from a normal pre-epoch fixture, derives the post-registration-processing checkpoint, and writes a separate diagnostic report. Do not pass that checkpoint to primary `run`, report a remainder-only time as `upgrade_ms`, or claim this optional capability for existing images. Unsupported commands fail explicitly. Preconsolidation sensitivity uses ordinary `run` with separately identified, verified sensitivity fixtures.

## Complete upgrade variants for A/B/C

An adapter supporting the A/B/C comparison must explicitly advertise and select its full versus key-only upgrade variant through documented options or separate images. Both execute the complete epoch-plus-upgrade from the normal pre-epoch boundary and emit standard v3 timing results with matrix metadata. Never infer the variant silently from whether requests happen to be present, or implement C by routing to the remainder-only diagnostic. Check the selected variant against its pinned expected-root manifest. The optional diagnostic command remains separate.
