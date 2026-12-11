# PQ-Orbit: PR #5989 upgrade benchmark

**Status: preparation and validation in progress.** No fixture release is published yet.

## Specification and boundary

- Proposal: [consensus-specs PR #5989](https://github.com/ethereum/consensus-specs/pull/5989).
- Exact spec: [`potuz/consensus-specs@b9bcbcc1829e2e674492847542f7e61049f62678`](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678).
- Transition: pinned Heze `BeaconState` to pinned PQ `BeaconState`, via [`upgrade_to_pq`](https://github.com/potuz/consensus-specs/blob/b9bcbcc1829e2e674492847542f7e61049f62678/specs/_features/pq/fork.md).
- Input boundary: after final Heze epoch processing and slot increment, immediately before the upgrade.
- Preset: mainnet; use the release's complete configuration and preset files.

The primary measurement includes the full upgrade. It excludes additional epoch/slot processing, post-fork blocks, networking, and signing. Follow the common [measurement procedure](../../docs/measurement.md).

## Fixture provenance

The initial large fixtures derive from finalized mainnet state root `0x4ea9ccebfcbc05206c482bac0b8f6d2c7d73678a032d7944534479e00f435784`, at slot `15849408`. That snapshot contains 2,422,256 historical validator records. The saturated registration scenario has 670,281 eligible self registrations.

**The distributed `state.ssz` uses the exact pinned specification's Heze schema.** Preparation uses Lighthouse's Gloas/Heze transitions as an intermediate step, then explicitly converts that intermediate state to the draft's field layout, types, and progressive-container mask before serializing it. The adapter removes fields absent from the pinned draft and includes its PQ registration fields. Consumers need the pinned spec's decoder, not a Lighthouse-specific file format.

Format compatibility is checked independently: the generated Python spec decodes the prepared SSZ and recomputes its pre-state root. Release verification additionally runs the Python upgrade and compares its post-state root with the Rust implementation.

The caveat concerns **history and provenance**. Preparation uses a synthetic fork schedule, advances one skipped Heze epoch, and seeds the registration scenarios. Historical roots retain values from that preparation rather than from an exact replay of the pinned Heze chain and registration-request history. The fixture is a synthetic input at the agreed upgrade boundary, not a claim that a live chain has reached this state. Each manifest records the limitation.

PQ key material is deterministic structural fixture data, not operational signing keys. Large scenarios preserve the observed queues instead of inflating them arbitrarily. Consolidation preserves validator indices and registry length.

## Planned scenario set

| Scenario | What it probes |
| --- | --- |
| All self-registered | Large valid self-registration set and many surviving candidates |
| Threshold only | All-self control with a higher requested sweep threshold |
| Consolidation | Many valid one-hop consolidation edges into distributed targets |
| Mixed | Intermediate self-registration/consolidation pattern |
| Low-balance survivors | Placeholder-key work and proposer rejection sampling, with explicit seed variants |
| High fan-in, optional | Coordinated many-to-one consolidation stress case |

The release catalog will identify exactly which verified cases are distributed. Small correctness cases exercise threshold edges, stale registrations, one-hop overwrite behavior, reserved legacy keys, slashed/exited records, pending queues, and builder-payment behavior.

The cases are selected controls and stresses, not a universal worst-case ranking. Consolidation changes both balance-transfer work and downstream candidate/key-processing work.

## Fixture package

Each large fixture archive will contain a canonical `state.ssz`, a versioned `manifest.json`, the effective configuration and presets, and reference-verification evidence. The manifest identifies the boundary, source provenance, pre-state checksum/root, scenario/seed, counts, and expected post-state root.

Large files will be attached to a tagged release. Small manifests and the catalog will live alongside this definition. Read the release notes for validation status; an expected root is never promoted from the timed implementation alone.

## Initial implementation

The first implementation is an isolated Lighthouse experiment based on upstream `unstable` commit `b1a5f6cb5065a48bfeb9d1da918fa641877ef110`. It implements the pinned schemas and complete upgrade without adding a production PQ fork. Its integration instructions and patch will be published after validation.

Other clients only need to load the prepared input and implement the pinned transition. They do not need the mainnet snapshot preparation pipeline.
