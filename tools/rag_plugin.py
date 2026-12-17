# SPDX-License-Identifier: EUPL-1.2
"""Managed retrieval over the active, authorized snapshot of the caller."""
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
