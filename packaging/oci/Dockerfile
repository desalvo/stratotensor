# SPDX-License-Identifier: EUPL-1.2
# CPU preview. No daemon starts by default. No model or credential in the image.
FROM rust:1-bookworm AS model
WORKDIR /src
COPY rust/strato-model/ ./rust/strato-model/
RUN cargo build --manifest-path rust/strato-model/Cargo.toml --release --locked --offline --bins --target-dir /out

FROM ubuntu:24.04 AS build
RUN apt-get update && apt-get install -y --no-install-recommends cmake g++ make libssl-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY --from=model /out/release/strato-export-decoder /out/release/strato-tokenize /rust/
COPY . .
RUN cmake -S . -B /build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
      -DSTRATO_PACKAGE_PREVIEW=ON -DSTRATO_ENABLE_NATIVE_SERVER=ON -DSTRATO_RUST_MODEL_BIN_DIR=/rust \
 && cmake --build /build --parallel 2 \
 && DESTDIR=/stage cmake --install /build --prefix /usr

FROM node:22-bookworm-slim AS node
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3 libstdc++6 libssl3t64 poppler-utils \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --create-home strato \
 && install -d -o strato -g strato -m 0700 /var/lib/stratotensor
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=build /stage/usr/ /usr/
USER 10001
WORKDIR /usr/share/stratotensor
ENV STRATO_STATE_DIR=/var/lib/stratotensor PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["/usr/bin/strato"]
CMD ["info"]
