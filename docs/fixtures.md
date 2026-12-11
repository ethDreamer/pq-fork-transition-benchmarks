# Fixtures: pre-epoch boundary

**The new pre-epoch fixture set is not published yet.** Protocol v0.3.0/interface v3 require new inputs. The released v0.1.0 archives are after-epoch states and remain available under the [legacy download instructions](fixtures-v0.1.md). They are not compatible with v3.

## Required new fixture package

Each scenario contains `state.ssz`, a format-v2 `manifest.json`, pinned configuration/presets, provenance and independent reference-verification evidence. The input is exact pinned-spec Heze SSZ after the final slot's `process_slot`, immediately before final Heze `process_epoch`.

The manifest records the new benchmark ID, `boundary_id: before_heze_epoch_processing`, `process_slot_completed: true`, `state_slot`, `pq_epoch`, `slots_per_epoch`, spec/configuration identity, input checksum/size/root, `expected_pre_upgrade_root` and `expected_post_root`. The intermediate root is after the Heze epoch transition and one slot increment; the final root is after the PQ upgrade. Use the fields in the [v3 result schema's manifest definition](../schemas/runner-result-v3.schema.json).

Retain archive SHA-256 verification, SSZ byte verification, independent root checks and all provenance caveats. Small correctness fixtures should include reference intermediate and final SSZ where practical. Large fixtures can supply verified roots rather than duplicate full states.

## Generation requirements

Regenerate from an earlier state. Apply scenario registrations before the final epoch transition, capture the input after `process_slot` and before `process_epoch`, then calculate both expected roots with an independent pinned-spec implementation. Reference verification must cover Heze epoch processing as well as the PQ upgrade.

Do not decrement an old fixture's slot and call it pre-epoch, reuse its expected roots without checking, or mutate registrations after the new checkpoint's epoch transition. A same-named scenario may produce different counts, balances and roots from the old release; record them rather than forcing old outputs.

The old `tools/verify_fixture.py` handles format-v1 archives only. It must be extended or replaced before new format-v2 fixtures ship; this contract update does not claim that current tooling or clients support the new boundary.
