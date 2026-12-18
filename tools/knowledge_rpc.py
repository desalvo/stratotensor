#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Bounded stdin/stdout adapter for the trusted local control service."""
from contextlib import nullcontext
import base64
import hashlib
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


SHEET_ACTIONS = {"preview-sheet", "ingest-sheet"}
MAX_UPLOAD = 1024 * 1024


def spreadsheet(store, action, body, managed=None):
    if os.environ.get("STRATO_KNOWLEDGE_SHEETS") != "1":
        raise ValueError("spreadsheet import disabled")
    from knowledge_import import extract_zip
    import zipfile
    import zlib
    import xml.etree.ElementTree as ET

    kind = body["format"]
    if kind not in ("xlsx", "ods") or len(body["sheet"].encode()) > 256:
        raise ValueError("invalid workbook selection")
    raw = base64.b64decode(body["data"], validate=True)
    if not 0 < len(raw) <= MAX_UPLOAD or base64.b64encode(raw).decode("ascii") != body["data"]:
        raise ValueError("invalid workbook encoding or size")
    try:
        text = extract_zip(raw, kind, body["sheet"] or None)
    except (zipfile.BadZipFile, ET.ParseError, RuntimeError, zlib.error,
            LookupError, OverflowError) as exc:
        raise ValueError("invalid workbook") from exc
    original = hashlib.sha256(raw).hexdigest()
    digest = hashlib.sha256(text).hexdigest()
    if action == "preview-sheet":
        return dict(source_format=kind, original_sha256=original, sha256=digest, text=text.decode())
    # Never trust the client to supply the cell text or provenance. Re-extract
    # from the uploaded bytes and bind both hashes to the reviewed preview.
    if original != body["original_sha256"] or digest != body["sha256"]:
        raise ValueError("workbook or selection changed")
    with (nullcontext(managed) if managed else KnowledgeIndex(store)) as index:
        return index.ingest(body["id"], body["label"], text,
                            source_format=kind, original_sha256=original, original=raw)


def dispatch(store, action, body, managed=None):
    schemas = {"list": set(), "search": {"query"}, "ingest": {"id", "label", "text"}, "delete": {"id"}, "ingest-url": {"id","label","url"},
               "refresh-url": {"id","revision"},
               "preview-sheet": {"format", "sheet", "data"},
               "ingest-sheet": {"format", "sheet", "data", "id", "label", "original_sha256", "sha256"}}
    if action == "search" and type(body) is dict and "source_id" in body:
        schemas["search"].add("source_id")
    if action not in schemas or type(body) is not dict or set(body) != schemas[action]:
        raise ValueError("invalid action or schema")
    if any(type(value) is not str for value in body.values()):
        raise ValueError("expected string fields")
    if action in SHEET_ACTIONS:
        return spreadsheet(store, action, body, managed)
    if action in ("ingest-url", "refresh-url"):
        allowed = hosts(os.environ.get("STRATO_KNOWLEDGE_WEB_HOSTS", ""))
        if not allowed:
            raise ValueError("web import disabled")
        if managed:
            from knowledge_web import download_page
            revision = None
            if action == "refresh-url":
                label, url, revision = managed.web_source(body["id"], body["revision"])
            else:
                label, url = body["label"], body["url"]
            raw, digest, final = download_page(url, allowed)
            return managed.ingest(body["id"], label, raw, source_format="web", original_sha256=digest,
                                  source_url=final, expected_revision=revision, original=getattr(raw,"original",None))
        if action == "refresh-url":
            if not re.fullmatch(r"[a-f0-9]{64}", body["revision"]):
                raise ValueError("invalid revision")
            return refresh_web(store, body["id"], allowed, body["revision"])
        return import_web(store, body["id"], body["label"], body["url"], allowed)
    with (nullcontext(managed) if managed else KnowledgeIndex(store)) as index:
        if action == "list":
            return {"sources": index.list()}
        if action == "search":
            return {"hits": index.search(body["query"], limit=5, source_id=body.get("source_id"))}
        if action == "ingest":
            return index.ingest(body["id"], body["label"], body["text"].encode("utf-8", errors="strict"))
        return {"deleted": index.delete(body["id"])}


def _darwin_vm_limit(resource, budget):
    # XNU compares both DATA and AS with the *whole* existing VM map.
    # Shared mappings on Apple Silicon can exceed 128 GiB. Probe AS only,
    # retaining the inherited hard cap until a finite soft cap is verified.
    key = resource.RLIMIT_AS
    soft, hard = resource.getrlimit(key)
    ceiling = min(v for v in (soft, hard, sys.maxsize - 1) if v != resource.RLIM_INFINITY)
    high = ceiling
    if high <= 0:
        raise ValueError("No VM allowance for Knowledge RPC")
    low = 0
    while high - low > 32 * 1024**2:
        mid = (low + high) // 2
        try:
            resource.setrlimit(key, (mid, hard))
        except ValueError:
            low = mid
        else:
            high = mid
    # low is a rejected bound, so rounding cannot increase the growth budget.
    # Never exceed either inherited cap. A rejected final limit aborts the RPC.
    return min(low + budget, ceiling)


def apply_limits():
    import resource
    for key, maximum in ((resource.RLIMIT_AS, 384 * 1024**2), (resource.RLIMIT_CPU, 8),
                         (resource.RLIMIT_CORE, 0)):
        if key == resource.RLIMIT_AS and sys.platform == "darwin":
            limit = _darwin_vm_limit(resource, maximum)
        else:
            soft, hard = resource.getrlimit(key)
            limit = min(v for v in (soft, hard, maximum) if v != resource.RLIM_INFINITY)
        resource.setrlimit(key, (limit, limit))
        if resource.getrlimit(key) != (limit, limit):
            raise ValueError("Knowledge RPC resource limit not applied")


def main():
    if len(sys.argv) != 3 or not Path(sys.argv[1]).is_absolute():
        return 2
    try:
        if sys.argv[2] in SHEET_ACTIONS or sys.argv[2] in ("sandbox-lib-context","sandbox-export","rag-search","search","mcp-search","rag-quotes","mcp-quotes"):
            apply_limits()
        raw = sys.stdin.buffer.read(MAX_REQUEST + 1)
        if not raw or len(raw) > MAX_REQUEST:
            raise ValueError("request size")
        body = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
        if sys.argv[2] in ("plugin-status","sandbox-sweep") and body=={} and os.environ.get("STRATO_ACCOUNTS")=="1":
            import workspace_store as workspace
            if sys.argv[2]=="sandbox-sweep":
                result=workspace.sweep(Path(sys.argv[1]))
            else:
                with KnowledgeIndex(sys.argv[1],managed=True) as index:
                    workspace.install(index.conn)
                    result=workspace.plugins(index.conn)
        elif os.environ.get("STRATO_ACCOUNTS") == "1":
            from accounts import handle, Denied
            try:
                result = handle(Path(sys.argv[1]), sys.argv[2], body)
            except Denied as e:
                print(json.dumps({"ok":False, "error":e.code}))
                return 0
        else:
            from knowledge_index import require_operator_plugin
            require_operator_plugin()
            result = dispatch(Path(sys.argv[1]), sys.argv[2], body)
        reply = {"ok": True, "data": result}
    except (SourceChanged, sqlite3.IntegrityError):
        reply = {"ok": False, "error": "conflict"}
    except (ValueError, RecursionError):
        reply = {"ok": False, "error": "invalid"}
    except (OSError, sqlite3.Error):
        reply = {"ok": False, "error": "unavailable"}
    print(json.dumps(reply, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
