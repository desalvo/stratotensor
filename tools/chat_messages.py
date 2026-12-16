#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Bounded JSON message validation and framing for the native ChatML tokenizer."""
import json
import struct

MAX_JSON = 131072
MAX_MESSAGES = 32
MAX_RENDERED = 16384
ROLES = {"system": 0, "user": 1, "assistant": 2}
START, END = "<|im_start|>", "<|im_end|>"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate message field")
        result[key] = value
    return result


def pack_messages(messages):
    if not isinstance(messages, list) or not 2 <= len(messages) <= MAX_MESSAGES or len(messages) % 2:
        raise ValueError("chat requires an explicit system turn, alternating user/assistant and final user")
    frame = bytearray(b"STRCHAT1" + struct.pack("<I", len(messages)))
    total = len(START + "assistant\n")
    for pos, message in enumerate(messages):
        expected = "system" if pos == 0 else "user" if pos % 2 else "assistant"
        if not isinstance(message, dict) or set(message) != {"role", "content"} or message["role"] != expected:
            raise ValueError("invalid message fields or order")
        content = message["content"]
        if not isinstance(content, str) or not content or START in content or END in content:
            raise ValueError("empty content or reserved ChatML marker")
        raw = content.encode("utf-8")
        total += len(START + expected + "\n" + END + "\n") + len(raw)
        if total > MAX_RENDERED:
            raise ValueError("rendered chat exceeds 16384 bytes")
        frame += struct.pack("<BI", ROLES[expected], len(raw)) + raw
    return bytes(frame)


def load_frame(raw):
    if len(raw) > MAX_JSON:
        raise ValueError("chat JSON exceeds 128 KiB")
    return pack_messages(json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object))
