# syntax=docker/dockerfile:1.7
# Build from the pq-fork-transition-benchmarks repository root:
#
#   docker buildx build --load -f clients/prysm/Dockerfile \
#     --build-arg ADAPTER_REVISION="$(git rev-parse HEAD)" -t pq-transition-bench-prysm .
#
# The Go version is the one Prysm's go.mod requires at PRYSM_REVISION. Both base images are
# pinned to multi-platform index digests that include linux/amd64 and linux/arm64.
ARG GO_IMAGE=golang:1.26.10-bookworm@sha256:5de7c99eb78ca5e515a4c340235d0955ec5964a5071c492c15503d7c267da473
ARG RUNTIME_IMAGE=debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

FROM ${GO_IMAGE} AS builder
ARG GO_IMAGE
ARG PRYSM_REVISION=773bf8233575af5d05aed92fba912244510e652a
ARG PATCH_SHA256=541892bc8e5ead0dfe487f44198e05346a4a4e177688bf520ef506ad22322805
# Commit of this repository the image is built from; pass it with --build-arg.
ARG ADAPTER_REVISION=unknown
ARG ADAPTER_VERSION=v0.3.1
ARG TARGETARCH
# GOTOOLCHAIN=local: never download another Go toolchain. Modules are verified against
# Prysm's go.sum. __BLST_PORTABLE__ makes Prysm's BLS dependency select its code path at run
# time instead of requiring ADX; the benchmark performs no BLS operations.
ENV GOTOOLCHAIN=local \
    GOFLAGS=-mod=readonly \
    CGO_ENABLED=1 \
    CGO_CFLAGS="-O2 -D__BLST_PORTABLE__"
WORKDIR /src/prysm
RUN git init -q && git remote add origin https://github.com/OffchainLabs/prysm.git \
    && git fetch -q --depth 1 origin "${PRYSM_REVISION}" \
    && git checkout -q --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "${PRYSM_REVISION}"
COPY clients/prysm/pq-transition-benchmark.patch /tmp/benchmark.patch
RUN printf '%s  /tmp/benchmark.patch\n' "${PATCH_SHA256}" | sha256sum -c - \
    && git apply --check /tmp/benchmark.patch && git apply /tmp/benchmark.patch
RUN --mount=type=cache,id=pq-bench-prysm-gomod-${TARGETARCH},target=/go/pkg/mod \
    go mod download
# Unit tests that need no fixture; fixture-driven tests are run against the built image.
RUN --mount=type=cache,id=pq-bench-prysm-gomod-${TARGETARCH},target=/go/pkg/mod \
    --mount=type=cache,id=pq-bench-prysm-gobuild-${TARGETARCH},target=/root/.cache/go-build \
    go test -count=1 ./tools/pq-transition-bench/
RUN --mount=type=cache,id=pq-bench-prysm-gomod-${TARGETARCH},target=/go/pkg/mod \
    --mount=type=cache,id=pq-bench-prysm-gobuild-${TARGETARCH},target=/root/.cache/go-build \
    BUILD_FLAGS="go build -trimpath -buildvcs=false -ldflags=-s,-w; CGO_ENABLED=1; CGO_CFLAGS=${CGO_CFLAGS}; GOFLAGS=${GOFLAGS}; GOTOOLCHAIN=local" \
    && go build -trimpath -buildvcs=false \
       -ldflags "-s -w \
         -X 'main.buildVersion=${ADAPTER_VERSION}' \
         -X 'main.buildAdapterRevision=${ADAPTER_REVISION}' \
         -X 'main.buildPrysmRevision=${PRYSM_REVISION}' \
         -X 'main.buildPatchSHA256=${PATCH_SHA256}' \
         -X 'main.buildFlags=${BUILD_FLAGS}' \
         -X 'main.buildToolchainImage=${GO_IMAGE}'" \
       -o /out/pq-transition-bench ./tools/pq-transition-bench \
    && { go version; \
         printf 'prysm=%s\npatch_sha256=%s\nadapter_revision=%s\nadapter_version=%s\ntoolchain_image=%s\ntarget_arch=%s\nbuild_flags=%s\n' \
           "${PRYSM_REVISION}" "${PATCH_SHA256}" "${ADAPTER_REVISION}" "${ADAPTER_VERSION}" "${GO_IMAGE}" "${TARGETARCH}" "${BUILD_FLAGS}"; \
         gcc --version | head -1; \
         sha256sum /out/pq-transition-bench; } > /out/build-info.txt

FROM ${RUNTIME_IMAGE} AS runtime
COPY --from=builder /out/pq-transition-bench /usr/local/bin/pq-transition-bench
COPY --from=builder /out/build-info.txt /usr/local/share/pq-transition-bench/build-info.txt
ARG PRYSM_REVISION=773bf8233575af5d05aed92fba912244510e652a
ARG PATCH_SHA256=541892bc8e5ead0dfe487f44198e05346a4a4e177688bf520ef506ad22322805
ARG ADAPTER_REVISION=unknown
ARG ADAPTER_VERSION=v0.3.1
LABEL org.ethereum.pq-benchmark.interface.version="3" \
      org.ethereum.pq-benchmark.benchmark-id="pq-orbit-pr5989-b9bcbcc-pre-epoch" \
      org.opencontainers.image.revision="${ADAPTER_REVISION}" \
      org.opencontainers.image.version="${ADAPTER_VERSION}" \
      io.ethdreamer.pq-benchmark.client="prysm" \
      io.ethdreamer.pq-benchmark.adapter-revision="${ADAPTER_REVISION}" \
      io.ethdreamer.pq-benchmark.spec-revision="b9bcbcc1829e2e674492847542f7e61049f62678" \
      io.ethdreamer.pq-benchmark.prysm-revision="${PRYSM_REVISION}" \
      io.ethdreamer.pq-benchmark.patch-sha256="${PATCH_SHA256}" \
      io.ethdreamer.pq-benchmark.cache-policies="prepared,prepared-cache-miss,cold,tree-warm" \
      io.ethdreamer.pq-benchmark.variants="full,key-only" \
      io.ethdreamer.pq-benchmark.key-only-variant="orbit-key-only-v1" \
      io.ethdreamer.pq-benchmark.key-only-baseline-spec-revision="ba67f6b06e2bfd082f0b70688c47b55c01b75a63" \
      io.ethdreamer.pq-benchmark.measurement-protocol="v0.3.0" \
      io.ethdreamer.pq-benchmark.fixture-format="2" \
      io.ethdreamer.pq-benchmark.fixture-release="v0.3.1"
LABEL org.opencontainers.image.title="PQ-Orbit pre-epoch fork-transition benchmark, Prysm adapter" \
      org.opencontainers.image.source="https://github.com/ethDreamer/pq-fork-transition-benchmarks" \
      org.opencontainers.image.description="Experimental Prysm adapter for the Heze-to-PQ benchmark: final Heze epoch processing plus the full or key-only upgrade_to_pq; no fixtures included; not a production PQ fork" \
      org.opencontainers.image.licenses="GPL-3.0"
USER 65532:65532
WORKDIR /
ENTRYPOINT ["/usr/local/bin/pq-transition-bench"]
CMD ["--help"]
