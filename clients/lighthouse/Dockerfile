# syntax=docker/dockerfile:1.7
# Build from the pq-fork-transition-benchmarks repository root.
# Upstream b1a5f6c has no rust-toolchain file; its Dockerfile pins Rust 1.91.0.
# This immutable multi-platform index supports native linux/amd64 and linux/arm64.
ARG RUST_IMAGE=rust:1.91.0-bookworm@sha256:e187887ec511b3d93e45c0231d2f0fd59f1347526c58aa86343aa83c74f3e1a9
FROM ${RUST_IMAGE} AS builder
ARG RUST_IMAGE
ENV PQ_BENCH_TOOLCHAIN_IMAGE=${RUST_IMAGE}
ARG LIGHTHOUSE_REVISION=b1a5f6cb5065a48bfeb9d1da918fa641877ef110
ARG PATCH_SHA256=d5a8ff344048d709699232109ea4d05a33b7f5b9a8028fa3beb25417ee547bb7
ARG PQ_BENCH_REVISION=8ebc1f4e1fbc144ce9761481008e40e1b5ac6774
ARG TARGETARCH
ENV CARGO_NET_GIT_FETCH_WITH_CLI=true CARGO_INCREMENTAL=0
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git cmake clang libclang-dev pkg-config libssl-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src/lighthouse
RUN git init && git remote add origin https://github.com/sigp/lighthouse.git \
    && git fetch --depth 1 origin "${LIGHTHOUSE_REVISION}" \
    && git checkout --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "${LIGHTHOUSE_REVISION}"
COPY clients/lighthouse/pq-transition-benchmark-v0.3.1.patch /tmp/benchmark.patch
RUN printf '%s  /tmp/benchmark.patch\n' "${PATCH_SHA256}" | sha256sum -c - \
    && git apply --check /tmp/benchmark.patch && git apply /tmp/benchmark.patch
RUN --mount=type=cache,id=pq-bench-cargo-registry-${TARGETARCH},target=/usr/local/cargo/registry \
    --mount=type=cache,id=pq-bench-cargo-git-${TARGETARCH},target=/usr/local/cargo/git \
    cargo build --locked --release -p pq_transition_bench \
    && mkdir -p /out \
    && cp target/release/pq-transition-bench /out/pq-transition-bench \
    && strip /out/pq-transition-bench \
    && { rustc --version --verbose; \
         printf 'lighthouse=%s\npatch_sha256=%s\nbenchmark_revision=%s\ntoolchain_image=%s\ntarget_arch=%s\n' \
          "${LIGHTHOUSE_REVISION}" "${PATCH_SHA256}" "${PQ_BENCH_REVISION}" "${PQ_BENCH_TOOLCHAIN_IMAGE}" "${TARGETARCH}"; \
         sha256sum /out/pq-transition-bench; } > /out/build-info.txt

RUN clang --version >> /out/build-info.txt

FROM debian:bookworm-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates libgcc-s1 libstdc++6 libssl3 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /out/pq-transition-bench /usr/local/bin/pq-transition-bench
COPY --from=builder /out/build-info.txt /usr/local/share/pq-transition-bench/build-info.txt
ARG LIGHTHOUSE_REVISION=b1a5f6cb5065a48bfeb9d1da918fa641877ef110
ARG PQ_BENCH_REVISION=8ebc1f4e1fbc144ce9761481008e40e1b5ac6774
ARG PATCH_SHA256=d5a8ff344048d709699232109ea4d05a33b7f5b9a8028fa3beb25417ee547bb7
LABEL org.ethereum.pq-benchmark.interface.version="3" \
      org.ethereum.pq-benchmark.measurement-protocol="v0.3.0" \
      org.ethereum.pq-benchmark.benchmark-id="pq-orbit-pr5989-b9bcbcc-pre-epoch" \
      org.ethereum.pq-benchmark.fixture-release="v0.3.1" \
      org.ethereum.pq-benchmark.variants="full,key-only" \
      org.ethereum.pq-benchmark.cache-policies="prepared,tree-warm,cold" \
      org.ethereum.pq-benchmark.key-only-definition="orbit-key-only-v1" \
      org.ethereum.pq-benchmark.key-only-baseline-spec-revision="ba67f6b06e2bfd082f0b70688c47b55c01b75a63" \
      org.opencontainers.image.revision="${PQ_BENCH_REVISION}" \
      org.opencontainers.image.version="v0.3.1" \
      io.ethdreamer.pq-benchmark.spec-revision="b9bcbcc1829e2e674492847542f7e61049f62678" \
      io.ethdreamer.pq-benchmark.lighthouse-revision="${LIGHTHOUSE_REVISION}" \
      io.ethdreamer.pq-benchmark.patch-sha256="${PATCH_SHA256}"
LABEL org.opencontainers.image.title="PQ-Orbit pre-epoch transition benchmark" \
      org.opencontainers.image.source="https://github.com/ethDreamer/pq-fork-transition-benchmarks" \
      org.opencontainers.image.description="Pinned Heze epoch, slot increment and one complete upgrade_to_pq (full or orbit-key-only-v1); no post-fork block"
USER 65532:65532
WORKDIR /results
ENTRYPOINT ["/usr/local/bin/pq-transition-bench"]
CMD ["--help"]
