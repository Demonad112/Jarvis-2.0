"""Compares the voices on Hugging Face with the checksums in OfflineNeuralTts.kt, without downloading the models.

A voice that changed there can no longer be downloaded by the app, and this prints the new values.
"""
import hashlib
import re
import sys
import urllib.request
from pathlib import Path

SOURCE = Path(__file__).parent.parent / "app/src/main/java/com/demonad112/jarvis/OfflineNeuralTts.kt"
SPEC = re.compile(r'spec\(\s*"([^"]+)".*?model = "([0-9a-f]{64})",\s*tokens = "([0-9a-f]{64})"', re.S)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def model_checksum(url):
    """The checksum is a header of the redirect to the file."""
    request = urllib.request.Request(url, method="HEAD")
    try:
        headers = urllib.request.build_opener(NoRedirect).open(request, timeout=30).headers
    except urllib.error.HTTPError as redirect:
        headers = redirect.headers
    return (headers.get("X-Linked-ETag") or "no checksum header").strip('"')


def get(url, **headers):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
        return response.read()


voices = SPEC.findall(SOURCE.read_text(encoding="utf-8"))
assert len(voices) == 5, f"Found {len(voices)} voices in {SOURCE.name}"
problems = 0
for voice, model, tokens in voices:
    base = f"https://huggingface.co/csukuangfj/vits-piper-{voice}/resolve/main"
    found_model = model_checksum(f"{base}/{voice}.onnx")
    found_tokens = hashlib.sha256(get(f"{base}/tokens.txt")).hexdigest()
    # sherpa-onnx ends the app when this is missing. It is stored at the end of the file.
    has_metadata = b"sample_rate" in get(f"{base}/{voice}.onnx", Range="bytes=-8192")
    ok = (found_model, found_tokens, has_metadata) == (model, tokens, True)
    problems += not ok
    print(f"{'ok' if ok else 'DIFFERENT'} {voice}\n  model  {found_model}\n  tokens {found_tokens}\n  metadata {has_metadata}")
sys.exit(1 if problems else 0)
