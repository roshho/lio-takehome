# Postgres 16 with current Alpine packages and a gosu built by a current Go toolchain
# (the upstream image's gosu embeds an older Go standard library with known CVEs).
# Stays on major version 16 so existing data volumes keep working.
FROM golang:alpine AS gosu
RUN CGO_ENABLED=0 GOBIN=/out go install -ldflags='-s -w' github.com/tianon/gosu@1.20

FROM postgres:16-alpine
RUN apk upgrade --no-cache
COPY --from=gosu /out/gosu /usr/local/bin/gosu
RUN gosu nobody true
