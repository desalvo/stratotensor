#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Bounded stdin/stdout adapter for the trusted local control service."""
import json
import os
import re
from pathlib import Path
import sqlite3
import sys

from knowledge_index import KnowledgeIndex, SourceChanged
from knowledge_web import import_web, refresh_web, hosts

MAX_REQUEST = 6 * 256 * 1024 + 4096


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = value
    return obj


def reject_constant(_):
    raise ValueError("nonfinite JSON")


def dispatch(store, action, body):
    schemas = {"list": set(), "search": {"query"}, "ingest": {"id", "label", "text"}, "delete": {"id"}, "ingest-url": {"id","label","url"},
               "refresh-url": {"id","revision"}}
    if action == "search" and type(body) is dict and "source_id" in body:
        schemas["search"].add("source_id")
    if action not in schemas or type(body) is not dict or set(body) != schemas[action]:
        raise ValueError("invalid action or schema")
    if any(type(value) is not str for value in body.values()):
        raise ValueError("expected string fields")
    if action in ("ingest-url", "refresh-url"):
        allowed = hosts(os.environ.get("STRATO_KNOWLEDGE_WEB_HOSTS", ""))
        if not allowed:
            raise ValueError("web import disabled")
        if action == "refresh-url":
            if not re.fullmatch(r"[a-f0-9]{64}", body["revision"]):
                raise ValueError("invalid revision")
            return refresh_web(store, body["id"], allowed, body["revision"])
        return import_web(store, body["id"], body["label"], body["url"], allowed)
    with KnowledgeIndex(store) as index:
        if action == "list":
            return {"sources": index.list()}
        if action == "search":
            return {"hits": index.search(body["query"], limit=5, source_id=body.get("source_id"))}
        if action == "ingest":
            return index.ingest(body["id"], body["label"], body["text"].encode("utf-8", errors="strict"))
        return {"deleted": index.delete(body["id"])}


def main():
    if len(sys.argv) != 3 or not Path(sys.argv[1]).is_absolute():
        return 2
    try:
        raw = sys.stdin.buffer.read(MAX_REQUEST + 1)
        if not raw or len(raw) > MAX_REQUEST:
            raise ValueError("request size")
        body = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
        result = dispatch(Path(sys.argv[1]), sys.argv[2], body)
        reply = {"ok": True, "data": result}
    except SourceChanged:
        reply = {"ok": False, "error": "conflict"}
    except (ValueError, RecursionError):
        reply = {"ok": False, "error": "invalid"}
    except (OSError, sqlite3.Error):
        reply = {"ok": False, "error": "unavailable"}
    print(json.dumps(reply, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
