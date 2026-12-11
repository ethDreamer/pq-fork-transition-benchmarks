# PQ-Orbit: PR #5989 upgrade benchmark

**Historical after-epoch suite, fixture release v0.1.0.** The [new pre-epoch contract](../pq-orbit-pr5989-b9bcbcc-pre-epoch/README.md) requires different inputs; this suite is unchanged. All six distributed mainnet-sized fixtures have independently verified expected output roots. The small correctness suite covers 11 cases. See the [catalog](fixture-catalog.json), [checksums](SHA256SUMS), and [download instructions](../../docs/fixtures-v0.1.md).

## Specification and boundary

- Proposal: [consensus-specs PR #5989](https://github.com/ethereum/consensus-specs/pull/5989).
- Exact spec: [`potuz/consensus-specs@b9bcbcc1829e2e674492847542f7e61049f62678`](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678).
- Transition: pinned Heze `BeaconState` to pinned PQ `BeaconState`, via [`upgrade_to_pq`](https://github.com/potuz/consensus-specs/blob/b9bcbcc1829e2e674492847542f7e61049f62678/specs/_features/pq/fork.md).
- Input boundary: after final Heze epoch processing and slot increment, immediately before the upgrade.
- Preset: mainnet; use the release's complete configuration and preset files.

The logical operation is the full upgrade. The primary comparison measures its residual work after preparation that can complete before the final Heze block, with ordinary operational caches available. Additional epoch/slot processing, post-fork blocks, networking, and signing are not executed by this fixture runner. Any new last-block-dependent PQ work moved into epoch processing must be reported separately; excluding ordinary epoch processing must not hide that additional cost. Cold and deliberately incomplete-cache runs are secondary experiments. The [measurement protocol v0.2.0](../../docs/measurement-v0.2.md) permits client-defined advance preparation, reported separately from remaining fork-time work. These same v0.1.0 fixtures and expected roots are reused unchanged. The original unprepared measurement procedure remains available in the v0.1.0 repository tag.

Reports separate [preprocessing, additional pre-upgrade work, and upgrade work](../../docs/results-v0.2.md#three-category-reporting-format). These fixtures directly exercise the third category; the second must be instrumented separately or explicitly marked unmeasured.

## Fixture provenance

The initial large fixtures derive from finalized mainnet state root `0x4ea9ccebfcbc05206c482bac0b8f6d2c7d73678a032d7944534479e00f435784`, at slot `15849408`. The source snapshot contains 2,422,254 historical validator records; pending-deposit processing during synthetic preparation adds two, giving the released fixtures 2,422,256 records. The saturated registration scenario has 670,281 eligible self registrations.

**The distributed `state.ssz` uses the exact pinned specification's Heze schema.** Preparation uses Lighthouse's Gloas/Heze transitions as an intermediate step, then explicitly converts that intermediate state to the draft's field layout, types, and progressive-container mask before serializing it. The adapter removes fields absent from the pinned draft and includes its PQ registration fields. Consumers need the pinned spec's decoder, not a Lighthouse-specific file format.

Format compatibility is checked independently: the generated Python spec decodes the prepared SSZ and recomputes its pre-state root. Release verification additionally runs the Python upgrade and compares its post-state root with the Rust implementation.

The caveat concerns **history and provenance**. Preparation uses a synthetic fork schedule, advances one skipped Heze epoch, and seeds the registration scenarios. Historical roots retain values from that preparation rather than from an exact replay of the pinned Heze chain and registration-request history. The fixture is a synthetic input at the agreed upgrade boundary, not a claim that a live chain has reached this state. Each manifest records the limitation.

PQ key material is deterministic structural fixture data, not operational signing keys. Large scenarios preserve the observed queues instead of inflating them arbitrarily. Consolidation preserves validator indices and registry length.

## Released scenario set

| Fixture ID | Compressed size | What it probes |
| --- | ---: | --- |
| `all-self` | 180.1 MiB | Large valid self-registration set and many surviving candidates |
| `consolidate` | 132.5 MiB | Many valid one-hop consolidation edges into distributed targets |
| `high-fan-in` | 131.8 MiB | Coordinated many-to-one consolidation, preserving ordinary pending-consolidation constraints |
| `low-participation` | 131.3 MiB | 8,192 low-balance survivors, placeholder-key work and proposer rejection sampling |
| `low-participation-seed-1` | 131.3 MiB | Same low-balance scenario with deterministic selection inputs, seed ID 1 |
| `low-participation-seed-2` | 131.3 MiB | Same low-balance scenario with deterministic selection inputs, seed ID 2 |

The two synthetic seed variants replace the RANDAO mixes used for current/next-epoch selection with SHA256 of the domain `pq-orbit-benchmark-seed-v1`, the seed ID as unsigned little-endian 64 bits, and the selected epoch as unsigned little-endian 64 bits. Their manifests identify the precise mix indices, source fixture, and changed provenance. The unseeded case retains the prepared state's selection inputs.

The separate correctness archive is approximately 107 KiB compressed. Its cases exercise threshold edges, stale registrations, one-hop overwrite behavior, reserved legacy keys, slashed/exited records, pending queues, and builder-payment behavior. All 11 cases match the literal Python spec's complete post-state SSZ bytes and root. The indexed Python reference was also checked against the literal implementation on those cases, including separate shuffle-projection comparisons; see [validation evidence](correctness/validation-evidence.json).

Mixed and threshold-only generation modes remain available in the implementation for additional experiments. They are not part of this release's independently verified fixture set.

The cases are selected controls and stresses, not a universal worst-case ranking. Consolidation changes both balance-transfer work and downstream candidate/key-processing work.

## Fixture package

Each large fixture archive contains a canonical `state.ssz`, a versioned `manifest.json`, the effective configuration and presets, and reference-verification evidence. The manifest identifies the boundary, source provenance, pre-state checksum/root, scenario/seed, counts, and expected post-state root.

Large files are attached to the tagged release. Small manifests and the catalog live alongside this definition. An expected root is never promoted from the timed implementation alone.

## Initial implementation

The first implementation is an isolated Lighthouse experiment based on upstream `unstable` commit `b1a5f6cb5065a48bfeb9d1da918fa641877ef110`. It implements the pinned schemas and complete upgrade without adding a production PQ fork. See the [integration instructions and patch](../../clients/lighthouse/README.md).

Other clients only need to load the prepared input and implement the pinned transition. They do not need the mainnet snapshot preparation pipeline.
