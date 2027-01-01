#!/usr/bin/env bash
set -euo pipefail

# Puts two things into android/app/ that git ignores. A build needs them once:
# - libs/: the official sherpa-onnx Android library. Stay on 1.x: from 2.0.0 the library
#   ignores the espeak data that Piper voices need.
# - src/main/assets/kws/: the model that hears "Hey JARVIS". Do not take its "-mobile" version:
#   library 1.13.8 fails on it. keywords.txt beside it is in git.
VERSION="1.13.8"
AAR_NAME="sherpa-onnx-${VERSION}.aar"
AAR_SHA256="633c24321e06b1fe79feafa03ea16cbc0f8a286641e2da3559bac91bdb13bd96"
KWS_NAME="sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
KWS_SHA256="f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a"
KWS_FILES="1e721676515bcd42a186979733981213c66c80db680e1cc582dfedf3be76e678  encoder.int8.onnx
f61ebd3eed3773a44d088d53dfae92dbb6aec4839f4dcaee2d402414741663a3  decoder.onnx
eae9da0c7e1e6c6a3f4cc42d167899c388f6c6701b94cb96320e4f55df79624c  joiner.int8.onnx
fd2ded4050a55d2b1578870ba8697d02371980217806b7558bd0a5cc60f3ba53  tokens.txt"
RELEASES="https://github.com/k2-fsa/sherpa-onnx/releases/download"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)/app"
AAR="${APP_DIR}/libs/${AAR_NAME}"
KWS_DIR="${APP_DIR}/src/main/assets/kws"

# Reads "checksum  file" lines.
check() {
    if command -v sha256sum >/dev/null; then
        sha256sum --check --status
    else
        shasum -a 256 --check --status
    fi
}

matches() {
    echo "$2  $1" | check
}

download() { # url, file, checksum
    echo "Downloading $1"
    curl -fL --retry 3 --connect-timeout 30 --max-time 900 --output "$2" "$1"
    if ! matches "$2" "$3"; then
        echo "Checksum mismatch for $1; not saved." >&2
        exit 1
    fi
}

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

if [[ -f "$AAR" ]] && matches "$AAR" "$AAR_SHA256"; then
    echo "Already there: ${AAR}"
else
    mkdir -p "${APP_DIR}/libs"
    download "${RELEASES}/v${VERSION}/${AAR_NAME}" "${work}/library.aar" "$AAR_SHA256"
    mv "${work}/library.aar" "$AAR"
    echo "Saved ${AAR}"
fi

mkdir -p "$KWS_DIR"
if (cd "$KWS_DIR" && check <<< "$KWS_FILES") 2>/dev/null; then
    echo "Already there: ${KWS_DIR}"
else
    download "${RELEASES}/kws-models/${KWS_NAME}.tar.bz2" "${work}/kws.tar.bz2" "$KWS_SHA256"
    part="epoch-12-avg-2-chunk-16-left-64"
    tar -xjf "${work}/kws.tar.bz2" -C "$work" "${KWS_NAME}/encoder-${part}.int8.onnx" \
        "${KWS_NAME}/decoder-${part}.onnx" "${KWS_NAME}/joiner-${part}.int8.onnx" "${KWS_NAME}/tokens.txt"
    mv "${work}/${KWS_NAME}/encoder-${part}.int8.onnx" "${KWS_DIR}/encoder.int8.onnx"
    mv "${work}/${KWS_NAME}/decoder-${part}.onnx" "${KWS_DIR}/decoder.onnx"
    mv "${work}/${KWS_NAME}/joiner-${part}.int8.onnx" "${KWS_DIR}/joiner.int8.onnx"
    mv "${work}/${KWS_NAME}/tokens.txt" "${KWS_DIR}/tokens.txt"
    (cd "$KWS_DIR" && check <<< "$KWS_FILES")
    echo "Saved ${KWS_DIR}"
fi
