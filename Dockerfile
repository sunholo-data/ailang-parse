FROM golang:1.26.12-bookworm AS builder

# Clone and build AILANG from source (pinned release — keep in sync with ailang.toml `ailang = ">=…"`)
ARG AILANG_REF=v1.7.0
ARG CACHE_BUST=0
RUN git clone --depth 1 --branch ${AILANG_REF} https://github.com/sunholo-data/ailang.git /ailang
WORKDIR /ailang
RUN CGO_ENABLED=0 go build -ldflags="-s -w" -o /usr/local/bin/ailang ./cmd/ailang/

# Install package dependencies from registry
WORKDIR /app
COPY ailang.toml ailang.lock ./
RUN ailang lock

# Runtime image
FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates poppler-utils && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/bin/ailang /usr/local/bin/ailang

WORKDIR /app
COPY docparse/ ./docparse/
COPY ailang.toml ailang.lock ./
COPY --from=builder /root/.ailang/ /root/.ailang/
COPY scripts/docker-entrypoint.sh /usr/local/bin/

# CLI-only: parse files via volume mount
# Usage: docker run -v $(pwd):/data docparse /data/file.docx
#        writes file.docx.json and file.docx.md to the mounted folder
# AI:    docker run -e GOOGLE_API_KEY=... -v $(pwd):/data docparse --ai gemini-3.5-flash-lite /data/file.pdf
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
