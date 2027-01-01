#!/usr/bin/env bash
set -euo pipefail

# Downloads the official sherpa-onnx v2.0.4 Android AAR into android/app/libs/
# for on-device offline Piper neural TTS (arm64-v8a release overhead ~31 MB).
VERSION="2.0.4"
DEST_DIR="$(cd "$(dirname "$0")/.." && pwd)/app/libs"
AAR_NAME="sherpa-onnx-${VERSION}.aar"
URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/v${VERSION}/${AAR_NAME}"

mkdir -p "$DEST_DIR"
echo "Downloading ${URL} -> ${DEST_DIR}/${AAR_NAME}"
curl -fL --retry 3 --output "${DEST_DIR}/${AAR_NAME}.tmp" "$URL"
mv "${DEST_DIR}/${AAR_NAME}.tmp" "${DEST_DIR}/${AAR_NAME}"
echo "Saved ${DEST_DIR}/${AAR_NAME}"
