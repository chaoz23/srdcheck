#!/usr/bin/env bash
# Fetch the official SRD 5.1 (2014 rules, CC-BY-4.0) PDF and verify its hash.
set -euo pipefail
cd "$(dirname "$0")"
URL="https://media.wizards.com/2023/downloads/dnd/SRD_CC_v5.1.pdf"
OUT="SRD_CC_v5.1.pdf"
# --retry alone covers only timeouts and 408/429/5xx. A mid-transfer HTTP/2
# stream error (curl exit 92) is not "transient" to curl, so it never retried
# and took main red on an upstream hiccup (#73). --retry-all-errors covers it.
# Trade-off: a genuine 4xx is now also retried (3 x 2s) before it fails.
curl -fL --retry 3 --retry-all-errors --retry-delay 2 -o "$OUT" "$URL"
shasum -a 256 -c "$OUT.sha256"
