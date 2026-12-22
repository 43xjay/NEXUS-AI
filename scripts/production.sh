#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
: "${NEXUS_PASSWORD:?Set NEXUS_PASSWORD in the host environment}"
: "${NEXUS_ORIGIN:?Set external https origin}"
export COOKIE_SECURE=1
exec docker compose up -d --build
