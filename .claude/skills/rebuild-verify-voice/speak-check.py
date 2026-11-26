#!/usr/bin/env python3
"""Speak one message through a running OpenMausBot server the way the speaker button does.

Usage: speak-check.py PORT VOICE [TEXT]   (VOICE is the bot's voice id, "" for the default; TEXT defaults to stdin)
It prepares the text with /api/tts/prepare, then renders every block with /api/tts/speak keeping 3 in flight
(the renderer's prefetch window), and exits non-zero unless every block comes back as audio.
"""
import concurrent.futures
import json
import sys
import urllib.error
import urllib.request

WINDOW = 3


def post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as res:
            return res.status, res.headers.get("content-type", ""), res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), e.read()


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    base = f"http://127.0.0.1:{sys.argv[1]}"
    voice = sys.argv[2] or None
    text = sys.argv[3] if len(sys.argv) > 3 else sys.stdin.read()
    status, _, raw = post(base, "/api/tts/prepare", {"text": text, "voiceId": voice})
    if status != 200:
        sys.exit(f"prepare failed: {status} {raw[:200]!r}")
    prepared = json.loads(raw)
    blocks = prepared.get("utterances") or []
    print(f"prepare: ready={prepared.get('ready')} blocks={len(blocks)}")
    if not prepared.get("ready") or not blocks:
        sys.exit("voice not ready, or nothing to speak")
    with concurrent.futures.ThreadPoolExecutor(WINDOW) as pool:
        results = list(pool.map(lambda block: post(base, "/api/tts/speak", {"text": block, "voiceId": voice}), blocks))
    failed = 0
    for i, (block, (code, mime, body)) in enumerate(zip(blocks, results)):
        ok = code == 200 and mime.startswith("audio/")
        failed += not ok
        detail = f"{len(body)} bytes {mime}" if ok else body[:160].decode(errors="replace")
        print(f"{i:>2} {code} {detail} | {block[:60]}")
    print("PASS: every block rendered" if not failed else f"FAIL: {failed} of {len(blocks)} blocks failed")
    sys.exit(1 if failed else 0)


main()
