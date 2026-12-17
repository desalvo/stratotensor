# Hybrid retrieval in managed chat

Install the matching stratotensor-rag package. An administrator can enable it in Plugins → Server plugins or through `strato plugin enable rag`. It starts disabled. A user must activate visible documents in Chat → My RAG documents → Save selection. Choose the retrieval method and inspect up to five results. Select up to three excerpts to include in the next message. The model may repeat private information in its answer. Review replies before sharing a chat or exported file.

| Method | When to use it | What happens |
| --- | --- | --- |
| Keywords | IDs, product codes, names and literal words | SQLite FTS5 with BM25. This is the default. |
| Semantic | A term or language differs from the text | Cosine similarity on local word vectors. Unrecognized queries produce no results. |
| Hybrid | Mixed queries | Combines both ranked lists. Unknown words can still match literally. |

Try indexing the sentence “The Aster archive keeps backups for 17 days.” Activate the source and search for **salvataggi giorni** in Hybrid. The built-in glossary recognizes both ideas across English and Italian. For a literal code such as XS748 use Keywords or Hybrid. A cosine score measures overlap in the chosen representation. It is not a probability that the answer is correct.

A change to the query, retrieval method or source clears the pending excerpts. Studio rechecks active visibility, source ID, label, content hash, original hash, format and URL before sending selected managed excerpts. Retrieved text stays untrusted. The prompt lists only the supplied reference numbers. Studio checks literal [S1], [S2] and similar numeric markers after generation. It flags a missing reference or an out-of-range number without rewriting the answer. A valid number does not establish factual support. A citation in a quoted example can also trigger a message.

The control service recognizes the standard quoted Studio envelope. Its generate response and final stream event include citation_review when applicable. It stores just the excerpt count in turn_context alongside the original turn. Managed history and shared conversations use that count to check the original reply, without disclosing the source text or names. A backup preserves this count. Deleting the chat removes it. Older turns have no count and are left unchecked. Raw downloads, exported transcripts and saved Library copies remain faithful to the model output and do not include the UI notice.

## Headless use

Use an authenticated session after the administrator has enabled RAG. The activate operation replaces the caller's selection. To preserve other active documents include their IDs too.

```sh
echo '{"ids":["policy"]}' | strato knowledge activate
echo '{"query":"salvataggi giorni","mode":"hybrid"}' | strato knowledge rag-search
echo '{"query":"backup","mode":"semantic","source_id":"policy"}' | strato knowledge rag-search
```

POST /api/v1/knowledge/rag-search takes query, optional source_id and optional mode (keyword, semantic or hybrid). No client-defined file, model or URL is accepted. A missing or forbidden source returns zero hits. The server intersects current permissions and activations before scoring. The response includes mode and hits. A vector search adds encoder (it-en-v1 or model SHA-256) and covered (at least one recognized query term). A hit carries the source hashes, format, URL when applicable, text and Unicode offsets. Its bm25 is null when it entered only via cosine. A missing cosine means it entered only via BM25. The audit event records mode, encoder and result count without the query or excerpt text.

Knowledge management searches all visible documents. Managed MCP searches only active ones. Both retain keyword retrieval. The separate single-operator bridge and standalone index remain lexical.

## How ranking works

Managed keyword searches build transient contentless FTS5 postings for the authorized scope in memory. This isolates corpus statistics including document frequency and mean length. It costs additional CPU and temporary memory for large selections. Standalone operator searches still use the persistent index directly.

The default encoder maps words from an original, limited English/Italian glossary to binary concept axes. It does not infer general sentence meaning or disambiguate words. An operator may replace it with reviewed static word vectors. Query and text use Unicode NFC, case folding and alphanumeric tokens. Unknown terms contribute no weight. For a dense model the encoder sums unit vectors of distinct recognized words and normalizes again. It scores each existing chunk by its best 64-word window at stride 48. A match needs cosine of at least 0.35. No query or passage vector is written to disk.

Hybrid ranks the top 20 passages from each channel, sums 1/(60 + rank) with ranks starting at 1 per channel, and merges by source and chunk. A tie favors a literal match, then source ID and chunk order. Only five excerpts are returned. The original source offsets remain attached to the whole retrieved chunk.

For known vector queries the scope must fit 4,096 chunks, 2 MiB of UTF-8 passages counting overlaps and a dense vector budget of 12 million scalar contributions. A larger scope fails with HTTP 422. Narrow the source selection or switch to Keywords. No partial ranking is returned. The original 1,000-byte query and 16 distinct term limits apply to all modes.

## Optional local vectors

For a small domain vocabulary, prepare an operator-approved UTF-8 file with one independent context per line. The words to associate should recur in similar contexts. This example produces a test model.

```sh
strato rag fit contexts.txt domain.vec
strato rag check domain.vec
```

Example contents of contexts.txt

```text
oak wooded forest
elm wooded forest
oak leaf trunk
elm leaf trunk
cloud hail rain
snow hail rain
cloud storm cold
snow storm cold
```

The offline command learns positive pointwise mutual information (PPMI) between words and the most frequent context terms. It reads only the supplied corpus and creates a new file with mode 0600. It has no application credentials or access to the Knowledge API. Run as the OS account that will read the model. The corpus limit is 2 MiB, 20,000 usable lines, 64 distinct terms per line and 50,000 unique terms. The learner keeps up to 4,096 repeated terms and 128 context axes, excluding terms present on every line. Tiny, uniform and excessive workloads can be rejected. This is a word association model, separate from training the chat model.

Alternatively provide a reviewed UTF-8 word2vec-style text subset. The first line holds the word count and dimensions separated by one space. Each subsequent line holds a unique single word up to 64 characters followed by finite decimal coordinates. Use 2–300 dimensions, at most 50,000 rows, 2 million coordinates, 8,192 bytes per row and 8 MiB total. Zero vectors, duplicate normalized words and symlink inputs are rejected.

Configure the managed server with both variables and restart it. Use the SHA-256 printed by check after independently verifying provenance. Keep the model in an operator-controlled directory outside the web root and account store.

```sh
export STRATO_RAG_VECTORS=/srv/stratotensor/models/domain.vec
export STRATO_RAG_SHA256=REPLACE_WITH_VERIFIED_LOWERCASE_SHA256
```

Every vector request verifies the same bytes it decodes. A missing, changed or invalid model returns HTTP 424. Keyword search remains available. Remove both variables and restart to restore the built-in glossary. Treat the training corpus and learned vocabulary as sensitive because they may reveal domain terms to every user of this encoder. Never fit a shared model on private user documents. Back up model files, digests and deployment configuration separately from the account archive. No network download, automatic learning or executable deserialization occurs.

## Evaluation

Run `python3 -B tests/test_rag.py` for the deterministic 12-source, 18-query English/Italian fixture, three no-match queries and separate learned-vector, integrity, authorization-scope and limit checks. It reports first-place matches, top-five matches and mean reciprocal rank with misses scored as zero. The fixture intentionally exercises the shipped vocabulary. Independent corpus evaluation and hardware scaling remain open.

The full hosted CPU workflow runs [managed_rag.py](../benchmarks/managed_rag.py) with pinned SmolLM2 weights. It records a baseline and two different synthetic retention facts. Retrieval, replacement, opt-in and transport are asserted. Answer numbers and citation markers are observations, not proof of grounding.
