#!/usr/bin/env bash
set -euo pipefail

# Puts the official sherpa-onnx Android library into android/app/libs/ (ignored by git).
# A build needs it once. Stay on 1.x: from 2.0.0 the library ignores the espeak data
# that Piper voices need.
VERSION="1.13.8"
SHA256="633c24321e06b1fe79feafa03ea16cbc0f8a286641e2da3559bac91bdb13bd96"
DEST_DIR="$(cd "$(dirname "$0")/.." && pwd)/app/libs"
AAR_NAME="sherpa-onnx-${VERSION}.aar"
TARGET="${DEST_DIR}/${AAR_NAME}"
URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/v${VERSION}/${AAR_NAME}"

matches() {
    if command -v sha256sum >/dev/null; then
        echo "${SHA256}  $1" | sha256sum --check --status
    else
        echo "${SHA256}  $1" | shasum -a 256 --check --status
    fi
}

if [[ -f "$TARGET" ]] && matches "$TARGET"; then
    echo "Already there: ${TARGET}"
    exit 0
fi

mkdir -p "$DEST_DIR"
trap 'rm -f "${TARGET}.tmp"' EXIT
echo "Downloading ${URL}"
curl -fL --retry 3 --connect-timeout 30 --max-time 900 --output "${TARGET}.tmp" "$URL"
if ! matches "${TARGET}.tmp"; then
    echo "Checksum mismatch for ${AAR_NAME}; not saved." >&2
    exit 1
fi
mv "${TARGET}.tmp" "$TARGET"
echo "Saved ${TARGET}"
