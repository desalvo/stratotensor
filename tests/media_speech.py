# SPDX-License-Identifier: EUPL-1.2
"""Pinned speech fixture and CPU recognition for the Studio browser test only."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import time
import urllib.request
import wave


def fixture():
    # Upstream test data, read in memory. Never unpack or execute the sdist.
    url = ("https://files.pythonhosted.org/packages/61/e7/"
           "13e0e787ff467218de880310d79cba14424f13b87171ac44af0bde1e428c/pocketsphinx-5.1.1.tar.gz")
    with urllib.request.urlopen(url, timeout=60) as response:
        archive = response.read(34_158_862 + 1)
    if hashlib.sha256(archive).hexdigest() != "675778b309a22dfc9b7d37f7621976bba491d2a5f8c59696bd77fd6d07271355":
        raise ValueError("unexpected PocketSphinx test archive")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as source:
        member = source.getmember("pocketsphinx-5.1.1/test/data/goforward.raw")
        if not member.isfile() or member.size != 89160:
            raise ValueError("invalid test recording")
        return source.extractfile(member).read()


def recognize(request):
    from pocketsphinx import Decoder
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from studio_providers import attach

    # Exercise the production capability check and input_audio conversion. The
    # local decoder replaces the provider's HTTP service only in this test.
    os.environ["STRATO_AUDIO_MODELS"] = "openai/audio-fixture"
    messages = request["messages"]
    attach(request["profile"], messages, request["media"])
    part = messages[-1]["content"][-1]
    if part["type"] != "input_audio" or part["input_audio"]["format"] != "wav":
        raise ValueError("missing WAV")
    audio = base64.b64decode(part["input_audio"]["data"], validate=True)
    with wave.open(io.BytesIO(audio), "rb") as wav:
        if wav.getparams()[:4] != (1, 2, 16000, 38400) or len(audio) != 76844:
            raise ValueError("expected a 2400 ms mono PCM excerpt")
        pcm = wav.readframes(wav.getnframes())
    if hashlib.sha256(pcm).hexdigest() != "afbe2bfd14331132af33e9cd0ea9f9d16d405651d00d47330db99c9f32c00b1b":
        raise ValueError("only the approved test excerpt is accepted")
    start = time.monotonic()
    decoder = Decoder(loglevel="ERROR")
    decoder.start_utt()
    decoder.process_raw(pcm, False, True)
    decoder.end_utt()
    hypothesis = decoder.hyp()
    if not hypothesis or not hypothesis.hypstr:
        raise ValueError("empty transcript")
    return dict(text=hypothesis.hypstr, seconds=time.monotonic() - start)


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture"]:
        sys.stdout.buffer.write(fixture())
    elif sys.argv[1:] == ["--recognize"]:
        print(json.dumps(recognize(json.load(sys.stdin))))
    else:
        sys.exit("expected --fixture or --recognize")
