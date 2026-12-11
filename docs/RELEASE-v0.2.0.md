# v0.2.0: client-defined preparation

This release updates the benchmark contract to accommodate client preprocessing and precaching. It reuses every fixture, configuration, and expected root from [v0.1.0](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.1.0) unchanged; there are no replacement state archives.

Clients may choose their own preparation algorithms, cache contents, state representation, and reuse policy. They report preparation costs with their own breakdown, then time the work remaining at the fork. Reports explain what inputs were used, when those inputs would be available, and how final updates or cache invalidation are handled. Retained memory and maintenance measurements are useful when available; no fixed internal phase layout is required.

[Container interface v2](container-interface-v2.md) allows arbitrary supported policy identifiers and client-defined preprocessing metadata. A universal preparation command or cache serialization format is not required. The original unprepared baseline and interface-v1 schema remain available; earlier measurements are not relabeled as prepared results.

The existing Lighthouse v0.1.0 images are now published for native `linux/arm64` and `linux/amd64`. They implement the original `cold`/`tree-warm` baseline, without advance migration preparation. Both passed native reference tests and anonymous pull/run verification. See [Docker instructions](../clients/lighthouse/DOCKER.md) and [publication evidence](../clients/lighthouse/published-images.json).

This is a measurement-contract release, not a change to the pinned Ethereum consensus proposal or an implementation of new Lighthouse precaching.
