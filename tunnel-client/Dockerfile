# syntax=docker/dockerfile:1.7
#
# OpenAI's tunnel-client (https://github.com/openai/tunnel-client), which
# connects the MCP server to ChatGPT over an outbound-only tunnel (ADR 0004).
# OpenAI publishes release binaries, not an image, so this builds one: the
# pinned release for the build platform, checked against the release's own
# SHA256SUMS.txt, on a slim base with CA certificates, as a non-root user.
#
# To upgrade, set from the new release:
#   TUNNEL_CLIENT_VERSION   its tag
#   *_SHA256                the tunnel-client-<version>-linux-*.zip lines of its
#                           SHA256SUMS.txt
#   *_ASSET_ID              those zips' asset ids:
#     gh api repos/openai/tunnel-client/releases/tags/<tag> \
#       --jq '.assets[] | select(.name|test("linux-(amd|arm)64.zip$")) | "\(.name) \(.id)"'
# The download goes through GitHub's release-asset API rather than the
# browser download link, which answered 504 for this release when it was
# pinned; the checksum, not the URL, is what vouches for the file.
#
# Configuration arrives at run time through the environment, never baked in:
# CONTROL_PLANE_TUNNEL_ID, CONTROL_PLANE_API_KEY, MCP_SERVER_URL.

# --- fetch -------------------------------------------------------------------
FROM debian:12.7-slim AS fetch

ARG TUNNEL_CLIENT_VERSION=v0.0.20
ARG TUNNEL_CLIENT_SHA256_AMD64=2f06ce5a17425c74a827e7038692936e973ae388e7eec728c40efee1fb5f139d
ARG TUNNEL_CLIENT_SHA256_ARM64=2d89946c23111eb910f1bd4e7c5c4bfedfd73ac0dc9828aefc36294cfeae491f
ARG TUNNEL_CLIENT_ASSET_ID_AMD64=718717443
ARG TUNNEL_CLIENT_ASSET_ID_ARM64=718717425
ARG TARGETARCH

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /fetch
RUN set -eu; \
    case "$TARGETARCH" in \
      amd64) sum="$TUNNEL_CLIENT_SHA256_AMD64"; asset="$TUNNEL_CLIENT_ASSET_ID_AMD64" ;; \
      arm64) sum="$TUNNEL_CLIENT_SHA256_ARM64"; asset="$TUNNEL_CLIENT_ASSET_ID_ARM64" ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    zip="tunnel-client-${TUNNEL_CLIENT_VERSION}-linux-${TARGETARCH}.zip"; \
    curl -fsSL --retry 3 -H "Accept: application/octet-stream" -o "$zip" \
      "https://api.github.com/repos/openai/tunnel-client/releases/assets/${asset}"; \
    echo "${sum}  ${zip}" | sha256sum -c -; \
    unzip -q "$zip" -d out; \
    test -x out/tunnel-client

# --- runtime -----------------------------------------------------------------
FROM debian:12.7-slim AS runtime

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 1000 tunnel \
    && useradd --system --uid 1000 --gid tunnel --home /home/tunnel --create-home \
         --shell /sbin/nologin tunnel

# Only the client and its licence files. The bundled cloudflared is left out:
# this setup uses the OpenAI control-plane tunnel, not a Cloudflare one.
COPY --from=fetch /fetch/out/tunnel-client /usr/local/bin/tunnel-client
COPY --from=fetch /fetch/out/LICENSE /fetch/out/NOTICE /usr/share/doc/tunnel-client/

USER tunnel
WORKDIR /home/tunnel

# Logs as JSON on stdout; health and the admin UI on loopback inside the
# container only (never published).
ENV LOG_FORMAT=json \
    HEALTH_LISTEN_ADDR=127.0.0.1:8080

ENTRYPOINT ["tunnel-client"]
CMD ["run"]
