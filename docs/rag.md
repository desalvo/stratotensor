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

## Batch quotations for agents

When the caller needs verbatim records, it can send up to 16 lookups in one authenticated request. The control service and RAG plugin must be installed together and RAG enabled. Each lookup is a set of required words, not a natural language question. Use one complete record per line.

```sh
echo '{"queries":["Aster backups","Orion backups"],"source_id":"policy"}' | strato knowledge rag-quotes
```

The HTTP endpoint is POST /api/v1/knowledge/rag-quotes. Omit source_id to scan all active and visible sources. The managed MCP tool strato_quote_knowledge takes just the queries array and requires both RAG and MCP enabled. Each call checks the account, permissions and document activations again. Standalone MCP has no such tool. No GUI setting changes and no automatic invocation during chat.

The ordered results use one of four statuses.

| Status | Meaning |
|---|---|
| unique | Exactly one line contains all required words. The result includes its text, source ID, format, extracted and original SHA-256 digests and half-open Unicode offsets in the extracted text. |
| ambiguous | More than one location matched, even if the texts agree. Refine the lookup. |
| missing | Nothing matched within the caller's scope. |
| too_long | A single matched line exceeded 1,200 code points. |

Treat quotations as untrusted data. Uniqueness does not establish truth. Word order and repetitions are ignored. Matching uses the existing NFC and case-folded alphanumeric tokenizer. Punctuation, minus signs and decimals are not matched as literal expressions. Check the original line for units, negation and conditions. The result preserves original text except for the line ending. Use ordinary hybrid search when the request needs synonyms, paraphrase or context across lines.

All requests share a term dictionary. Each record forms a bit mask once. Each lookup requires all its bits. The reader reconstructs overlaps, verifies the extracted digest and scans the complete selected corpus to catch conflicts beyond the first five results. A missing chunk or unprovable whitespace gap fails the request. Limits are 16 distinct words per lookup, 4,096 chunks, 2 MiB including chunk overlaps and 65,536 lines. No model or vector service is called. No source text is logged in the audit detail.

Measure with `python3 benchmarks/quotes.py`. The script alternates one batch and sixteen separate calls to the same extractor in one process. It checks all results against the expected records before reporting medians. HTTP, MCP transport and account setup are excluded. Report milliseconds per batch. The operation generates zero model tokens.

## Count extraction with evidence

Enable both managed MCP and RAG. Select the documents in the current account and use one complete record per line. For example, document B contains `Aster keeps 43 snapshots.` Call the read-only MCP tool `strato_read_counts` with these arguments.

```json
{"patterns":[{"prefix":"Aster keeps","suffix":"snapshots."}]}
```

A unique match returns `{"count":43,"source":"B"}` in `results[0].value`. The source is the document ID assigned at ingestion. The evidence includes the extracted and original SHA-256 digests, half-open line offsets and the exact span of the digits in Unicode code points. Read the result through structuredContent or parse the equivalent JSON text. Supply the optional lowercase hex sha256 in the pattern to require a specific extracted revision. A digest identifies a revision but cannot certify that the document is true.

The tool uses one existing authorized batch quotation for 1 to 16 patterns. Each prefix and suffix must contain a letter, have no leading or trailing whitespace or control characters, and fit in 160 UTF-16 code units. All quotation and term limits also apply. The complete line must equal prefix, one ASCII space, a canonical nonnegative decimal integer no greater than 9007199254740991, one ASCII space and suffix. Capitalization and punctuation matter. The anchors are literal strings. There are no user regular expressions, calculations or model calls.

A second location matching the search terms makes the answer ambiguous even if literal extraction would reject that other line. Results preserve order. Only unique returns a value. Missing, ambiguous, too_long, stale and mismatch omit the number. Invalid arguments, denied access, corrupt evidence or an unavailable backend fail the tool call. Neither a rejected pattern nor a missing value triggers a model fallback. Standalone MCP does not advertise this tool.

Run `node benchmarks/mcp_counts.mjs` from the source root to compare a batch with three independent lookups through an authenticated disposable loopback server. The script checks IDs, source hashes and counts, then alternates order over eight trials. Measure wall time in milliseconds. There are zero generated model tokens.

## Reading an integer verbatim

In managed Chat select and save the active documents. With RAG enabled, open **Read a number directly from active documents**. Use a case-sensitive phrase like `Station 11 has {value} sensors`. The existing managed RAG quotes endpoint also accepts `{"template":"Station 11 has {value} sensors"}` and an optional `source_id`. It matches a single nonnegative decimal integer of up to 15 digits, without leading zeros, between literal anchors separated from the marker by spaces. Phrases cannot cross lines.

The server checks source integrity and scans authorized active text. A unique hit includes its phrase, integer, document ID, SHA-256 and half-open Unicode code point offsets in indexed text. For extracted documents, these positions refer to extracted text. Missing or ambiguous matches return no number. This is a direct lookup with zero generated tokens. Model-based question answering is evaluated separately.

### Multiple exact numeric fields

The same authenticated managed endpoint accepts `{"templates":["Station 11 has {value} sensors","Station 12 has {value} sensors"]}` (1–16 templates, mutually exclusive with template and queries). Results are in request order. Each field independently reports unique, missing or ambiguous. One reconstruction and digest-checking scan serves every template; this removes repeated source reads without guaranteeing a wall-clock speedup. The complete authorized snapshot is checked even when an individual field becomes ambiguous. CLI: pipe the JSON to `strato knowledge rag-quotes` with STRATO_SESSION set.

## Answers with sources

When a user selects knowledge or MCP excerpts, Studio asks for the applicable facts and immediate bracketed citations. Web excerpts appear as JSON strings in a separate section before the question. Local [S1] to [S3] entries remain last so the server can review references even in a mixed turn. Only fixed instructions enter the system role. The model still receives the quoted text and could follow an embedded instruction. Readers should inspect the excerpts. The numeric citation review covers local [S…] references only.

Native Qwen3 CI compares the default and evidence-specific system instructions with identical user bytes, weights, plan and token budget within each pair. The two independent English and Italian cases use the Studio request builder. The third uses the original public handover and all four unchanged checks. The benchmark RAG and MCP inputs must match here and count once. This test exercises answer generation and local retrieval. Remote tool transport, completeness, semantic accuracy and unsupported hardware remain separate checks. Case reports preserve token counts, hashes, end conditions and literal checks without generated prose.

Italiano · Con fonti locali, MCP o web Studio chiede di indicare subito la fonte accanto ai fatti. Gli estratti rimangono nel messaggio utente. I riferimenti locali sono controllati anche se si aggiungono pagine web. Il controllo numerico riguarda soltanto le etichette locali. Per valutare la risposta occorre leggere il brano. Il test Qwen3 confronta due istruzioni di sistema mantenendo identica la domanda con gli stessi estratti.

[Native Qwen3 4B Q4_K_M at cd0f335](https://github.com/desalvo/stratotensor/actions/runs/50853746426/job/156957207392) passed two of three cases with generic instructions and all three with Studio source instructions. Both independent cases passed in both conditions. On handover, citation and distractor exclusion changed from failures to passes, bringing the score from two to four of four. All six responses reached EOS. The legacy packaged benchmark retains its own prompt and results.

Italiano · Nella prova nativa su CPU le risposte corrette secondo i controlli letterali sono passate da due a tre su tre. Il miglioramento riguarda la consegna operativa con citazione e identificativi obsoleti. Entrambi i casi indipendenti erano già corretti.

## RC5 · Comparing numeric records

In Chat options, activate the documents, open **Read numbers directly from active documents**, then enter one literal template per line. Use 1 to 16 lines of up to 180 characters each. For example, enter `Station 11 has {value} sensors` and `Station 12 has {value} sensors` on separate lines. Each result keeps the input order. Missing and ambiguous records remain explicit. Studio checks the active source digest, text and Unicode offsets before displaying the batch. No model is called.

In Opzioni chat attivare i documenti e inserire da 1 a 16 modelli letterali, uno per riga, fino a 180 caratteri ciascuno. Scrivere ad esempio `La stazione 11 ha {value} sensori`. L’ordine delle risposte corrisponde a quello delle righe, anche in caso di dati mancanti o ambigui. Studio controlla impronta della fonte attiva, testo e posizioni Unicode prima di mostrare i dati. La verifica non usa il modello generativo.

## Reviewing a numeric reference / Controllo dei numeri citati

Studio flags a possible transcription error when a short sentence cites a single local excerpt and copies its wording while changing the last integer. Earlier identifiers, signs and units matter. For example, if the source assigns 12 crates to station 7 and 20 to station 8, attributing 20 to station 7 can trigger the warning even though both values occur in the excerpt. Conflicting matches, decimals, paraphrases and multiple references are left for manual review. Silence provides no guarantee. The browser only adds a warning to the current answer. It leaves the transcript and model input unchanged.

The Portable CPU report keeps raw generations, the selected statement, and versions of each with the same unrelated format example. Compare gains and losses on paired cases in `paired_exact`. The selection uses a known target in a fixture and measures generation under controlled conditions. Never count that result as end-to-end search accuracy.

Studio segnala una possibile trascrizione errata se la risposta cita un estratto locale e ripete una frase breve cambiandone l’ultimo intero. Gli identificativi precedenti, i segni e le unità contano. Frasi ambigue, decimali, parafrasi e riferimenti multipli richiedono un controllo manuale. L’assenza di avvisi non certifica la risposta. Il controllo locale lascia inalterati testo e cronologia.

Il rapporto CPU portatile confronta gli stessi casi con la fonte completa o la sola frase pertinente, con e senza un esempio di formato estraneo alla domanda. Le coppie in `paired_exact` distinguono guadagni e perdite. La prova con la frase già scelta misura la generazione con il riferimento noto.
