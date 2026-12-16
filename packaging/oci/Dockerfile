# SPDX-License-Identifier: EUPL-1.2
# Preview headless CLI container, no inference server and no GPU SDK.
FROM ubuntu:24.04 AS build
RUN apt-get update && apt-get install -y --no-install-recommends cmake g++ make && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY . .
RUN cmake -S . -B /build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF && cmake --build /build --parallel 2 && cmake --install /build --prefix /stage
FROM node:22-bookworm-slim AS node
FROM ubuntu:24.04
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=build /stage/bin/ /usr/local/bin/
COPY apps/control /opt/stratotensor/apps/control
COPY apps/cluster /opt/stratotensor/apps/cluster
COPY apps/shared /opt/stratotensor/apps/shared
RUN useradd --system --uid 10001 --create-home strato && mkdir -p /var/lib/stratotensor && chown strato /var/lib/stratotensor
USER 10001
ENV STRATO_STATE_DIR=/var/lib/stratotensor
ENTRYPOINT ["node","/opt/stratotensor/apps/control/cli.mjs"]
CMD ["info"]
