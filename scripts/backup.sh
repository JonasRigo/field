#!/bin/bash
# Keep the release backup independent from the Termux app's data.
set -euo pipefail
umask 077
cd /work/app
target=${1:-/sdcard/Download}
test -d "$target"
archive=$(mktemp "$target/field-source-$(date +%Y%m%d)-XXXXXXXX.tar.gz")
tar -czf "$archive" --exclude='__pycache__' --exclude='*.egg-info' \
    README.md LICENSE CONTRIBUTING.md SECURITY.md pyproject.toml assets.json .gitignore \
    bin/field scripts/*.sh scripts/*.py src/field/*.py tests/*.py \
    docs/*.md docs/field.svg docs/versions.txt docs/retrieval.jsonl docs/synthesis.jsonl fixtures/*.json fixtures/*.html
tar -tzf "$archive" >/dev/null
sha256sum "$archive"
