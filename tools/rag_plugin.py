# SPDX-License-Identifier: EUPL-1.2
"""Managed retrieval over the active, authorized snapshot of the caller."""
import hashlib
import re
from knowledge_index import query_expression
import rag_vectors

API = 1
USES_KNOWLEDGE = True
MAX_CHUNKS = 4096
MAX_BYTES = 2 * 1024**2
POOL = 20


def semantic(index, ids, query):
    model = rag_vectors.encoder()
    vector = model.vector(rag_vectors.words(query))
    if not vector or not ids:
        return model.identity, bool(vector), []
    marks = ",".join("?" for _ in ids)
    scope = index.conn.execute(f"""SELECT s.id,s.label,s.sha,c.ordinal,c.lo,c.hi,c.text,
        s.source_format,s.original_sha,s.source_url FROM chunks c JOIN sources s ON s.id=c.source_id
        WHERE s.id IN ({marks}) LIMIT ?""", (*ids, MAX_CHUNKS+1))
    candidates = []
    size = 0
    for i, (doc, label, sha, chunk, start, end, text, fmt, original, url) in enumerate(scope):
        size += len(text.encode())
        if i >= MAX_CHUNKS or size > MAX_BYTES:
            raise rag_vectors.Limit("narrow selection")
        cosine = model.similarity(vector, text)
        if cosine >= 0.35:
            candidates.append(dict(source_id=doc, label=label, sha256=sha, chunk=chunk,
                start=start, end=end, text=text, offset_unit="unicode-code-points",
                source_format=fmt, original_sha256=original, source_url=url, bm25=None, cosine=cosine))
    candidates.sort(key=lambda h: (-h["cosine"], h["source_id"], h["chunk"]))
    return model.identity, True, candidates[:POOL]


def rank(keywords, vectors):
    # Reciprocal rank fusion avoids comparing the magnitudes of BM25 and cosine.
    combined = {}
    scores = {}
    for results in (keywords, vectors):
        for rank, hit in enumerate(results, 1):
            key = hit["source_id"], hit["chunk"]
            if key not in combined:
                combined[key] = dict(hit)
            elif "cosine" in hit:
                combined[key]["cosine"] = hit["cosine"]
            scores[key] = scores.get(key, 0.) + 1/(60+rank)
    # Prefer literal matches at a tied rank, then stable source and chunk order.
    order = sorted(scores, key=lambda k: (-scores[k], combined[k]["bm25"] is None, k))
    return [combined[key] for key in order[:5]]


def retrieve(index, query, source_id, permitted, mode="keyword"):
    if mode not in ("keyword", "semantic", "hybrid"):
        raise ValueError("invalid retrieval mode")
    query_expression(query)
    ids = sorted(x for x in permitted if source_id is None or x == source_id)
    if mode == "keyword":
        return dict(mode=mode, hits=index.search(query, 5, permitted=ids))
    identity, covered, vectors = semantic(index, ids, query)
    keywords = index.search(query, POOL, permitted=ids) if mode == "hybrid" else []
    return dict(mode=mode, encoder=identity, covered=covered, hits=rank(keywords, vectors))


def quotes(index, queries, permitted, source_id=None):
    """Compile literal term sets into bit masks and return unique whole-line spans.

    One request, one caller-scoped snapshot. No free-form answer, prompt, LLM
    or persistent term cache. A second matching position invalidates a quote.
    """
    if type(queries) is not list or not 1 <= len(queries) <= 16:
        raise ValueError("quote batch size")
    bits, masks = {}, []
    for query in queries:
        query_expression(query)
        terms = set(rag_vectors.words(query))
        if not 1 <= len(terms) <= 16 or any(len(word) > 64 for word in terms):
            raise ValueError("quote terms")
        mask = 0
        for word in terms:
            mask |= bits.setdefault(word, 1 << len(bits))
        masks.append(mask)

    matches = [None] * len(queries)
    for doc, sha, original, fmt, start, record in records(index, permitted, source_id):
        found = 0
        for word in rag_vectors.words(record):
            found |= bits.get(word, 0)
        if found:
            for i, mask in enumerate(masks):
                if found & mask != mask:
                    continue
                if matches[i] is not None:
                    matches[i] = dict(status="ambiguous")
                elif len(record) > 1200:
                    matches[i] = dict(status="too_long")
                else:
                    matches[i] = dict(status="unique", source_id=doc, sha256=sha,
                        original_sha256=original, source_format=fmt, start=start,
                        end=start+len(record), offset_unit="unicode-code-points", text=record)
    return dict(mode="literal-lines-v1", generated_tokens=0,
                results=[hit or dict(status="missing") for hit in matches])


def records(index, permitted, source_id):
    # Read every matching line, including records that straddle chunk overlaps.
    # Stopping after a top-k ranking could turn conflicting answers into one.
    ids = sorted(x for x in permitted if source_id is None or x == source_id)
    scanned = total = lines = 0
    for doc in ids:
        meta = index.conn.execute(
            "SELECT sha,original_sha,source_format,size FROM sources WHERE id=?", (doc,)).fetchone()
        if not meta:
            continue
        sha, original, fmt, size = meta
        if size > MAX_BYTES - total:
            raise rag_vectors.Limit("narrow selection")
        parts = []
        end = 0
        sheet = fmt in ("xlsx", "ods")
        for lo, hi, part in index.conn.execute(
                "SELECT lo,hi,text FROM chunks WHERE source_id=? ORDER BY ordinal", (doc,)):
            scanned += 1
            total += len(part.encode())
            if scanned > MAX_CHUNKS or total > MAX_BYTES:
                raise rag_vectors.Limit("narrow selection")
            if lo < 0 or hi > size or hi-lo != len(part) or hi <= end:
                raise ValueError("invalid span")
            if lo > end:
                # The sheet importer omits LF separators. Other omitted
                # whitespace cannot be reconstructed reliably.
                if not sheet:
                    raise ValueError("incomplete source")
                parts.append("\n" * (lo-end))
            parts.append(part[max(0, end-lo):])
            end = hi
        raw = "".join(parts).encode()
        if sheet and len(raw) < size:
            raw += b"\n" * (size-len(raw))
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("unverified source")
        start = 0
        for line in raw.decode().split("\n"):
            lines += 1
            if lines > 65536:
                raise rag_vectors.Limit("narrow selection")
            record = line.removesuffix("\r")
            yield doc, sha, original, fmt, start, record
            start += len(line)+1


def integer_pattern(template):
    if not isinstance(template, str) or not 1 <= len(template) <= 180 or template.count("{value}") != 1:
        raise ValueError("one value marker required")
    before, after = template.split("{value}")
    if (not before.strip() or not after.strip() or not before[-1].isspace() or not after[0].isspace()
            or template != template.strip() or any(ord(c) < 32 or c in "{}" for c in before+after)):
        raise ValueError("two literal anchors required")
    return re.compile(r"(?<!\w)" + re.escape(before) + r"(0|[1-9][0-9]{0,14})" +
                      re.escape(after) + r"(?!\w)")


def integers(index, templates, permitted, source_id=None):
    """Read up to 16 literal numeric fields in one integrity-checked scan."""
    if type(templates) is not list or not 1 <= len(templates) <= 16:
        raise ValueError("integer batch size")
    patterns = [integer_pattern(t) for t in templates]
    found = [None] * len(patterns)
    for doc, sha, original, fmt, start, record in records(index, permitted, source_id):
        for i, pattern in enumerate(patterns):
            if found[i] and found[i]["status"] == "ambiguous":
                continue
            offset = 0
            while (match := pattern.search(record, offset)) is not None:
                if found[i]:
                    found[i] = dict(status="ambiguous")
                    break
                offset = match.start()+1
                found[i] = dict(status="unique", source_id=doc, sha256=sha, original_sha256=original,
                                source_format=fmt, text=match[0], value=int(match[1]),
                                start=start+match.start(), end=start+match.end(),
                                value_start=start+match.start(1), value_end=start+match.end(1),
                                offset_unit="unicode-code-points")
    return dict(mode="exact-integer-v1", generated_tokens=0,
                results=[hit or dict(status="missing") for hit in found])


def integer(index, template, permitted, source_id=None):
    return integers(index, [template], permitted, source_id)
