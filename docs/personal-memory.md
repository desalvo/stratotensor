# Personal memory

## English

In an authenticated Studio session, open **Chat → Personal memory → Manage memory**. The mode applies across devices for the signed-in account. Operator tokens have no personal profile.

| Mode | What goes to the local model | Automatic updates |
|---|---|---|
| Off (default) | No saved notes | None |
| Use saved notes only | Matching topics and general preferences, including previously learned notes | None |
| Adaptive | The same selection | Short explicit declarations after a completed, saved text turn |

Choose **Matching topic** for a project detail like “I run StratoTensor on Rocky Linux”. Choose **General preference** for a recurring style choice. Try “I prefer brief answers” in adaptive mode. Wait until Studio reports the save, start a new conversation and ask a question. The supplied count shows how many notes reached the model. A small model may ignore them.

Recognizable name declarations such as “My name is Mira” are reserved for direct questions like “What is my name?”. Asking about an unrelated topic or mentioning a name in passing leaves the introduction out of the profile context. “Do not use memory” skips note selection and learning for this turn. These shortcuts use simple English and Italian patterns. For reliable control use the pause button. Earlier turns already in the chat can contain your name.

**Pause for this chat** applies to subsequent turns. **New conversation** clears the pause and the current message history. Earlier replies can still contain personal details. Review them before sharing. **Forget** removes one note. **Forget all and turn off** clears your profile notes and disables memory. These actions leave existing messages and previous backups intact. Deleting a conversation does not remove independent memories.

## Italiano

Accedi a Studio e apri **Chat → Personal memory → Manage memory**. La scelta vale per il tuo account anche su altri dispositivi. La memoria parte spenta. Con **Use saved notes only** il modello riceve note già salvate. Con **Adaptive** può anche registrare dichiarazioni brevi e dirette dopo aver salvato una risposta completa.

Per una preferenza generale prova «Preferisco risposte brevi». Per un’informazione legata a un argomento prova «Ricorda che uso Rocky Linux per StratoTensor». Attendi la conferma, apri **New conversation** e chiedi «Come avvio StratoTensor su Linux?». Sotto la risposta trovi il numero di note fornite al modello. Il modello può ignorare una preferenza o ripeterla nella risposta. Rileggi il testo prima di condividerlo.

Il server riserva le presentazioni riconoscibili, ad esempio «Mi chiamo Mira», alle richieste dirette come «Come mi chiamo?». Una semplice menzione del nome o una domanda su un altro argomento lascia la presentazione fuori dal contesto personale. «Non usare la mia memoria» sospende la selezione delle note e l’apprendimento per il singolo turno. Queste scorciatoie riconoscono alcune formule italiane e inglesi. Per un controllo esplicito usa il pulsante di pausa. I messaggi precedenti della chat possono già contenere il nome.

**Edit** consente di correggere una nota, **Forget** la elimina e **Pause for this chat** sospende lettura e apprendimento dai messaggi successivi. La nuova conversazione ripristina la modalità dell’account. **Forget all and turn off** elimina tutte le note e spegne la memoria. I messaggi precedenti e le copie di sicurezza restano separati. Cancellare una chat lascia intatte le note.

## Selection and data handling

The server derives ownership from the active session. Even an application administrator cannot select another account through these routes. The database and its backups are sensitive. Text is stored unencrypted in the live SQLite database. Use [encrypted recovery](recovery.md), restrict host access and protect previous backups. Removing an account cascades to its profile, including when document ownership is transferred.

Each account can keep 64 notes of one line, up to 160 characters and 240 UTF-8 bytes each. A full profile stops accepting new notes. Language, writing style and general preferences are eligible across topics. Recognized name declarations require a direct name request. Arbitrary free-form notes may contain identifying information that these rules cannot recognize. Topic notes require overlapping words of three or more characters after case folding and common-word filtering. Overlap, repeated confirmations (weighted up to five) and recency rank the candidates. At most three notes with a combined 240-byte text budget are quoted in the final user turn. They never become system instructions. This is a local rule-based selection process. Model weights stay unchanged.

Adaptive mode recognizes explicit Italian and English introductions, preference statements and “Ricorda che” or “Remember that” declarations. A new recognized name, answer length or language replaces the previous learned value in that category. Other statements are stored by topic. Repeating a learned statement increases its confirmation count. An edited note becomes manual. The learner skips turns with attachments or RAG excerpts, incomplete turns, assistant messages and previous turns. Common credential patterns are rejected, but the filter cannot detect every secret. Avoid sensitive information. Corrections and deletions invalidate pending writes. A request already delivered to the model cannot be recalled.

History, exports and share links receive the original question and the model's actual answer. Private context is excluded from the saved question and from audit metadata. Earlier conversation text can still influence the model after a pause. Start a fresh conversation and pause memory before asking a question that should not use prior context.

## Measured behavior

The [paired trained-model check](../.handoff/personalization.md) reports correct mentions, exact responses, conflicting instructions, context exhaustion and latency separately. Memory can influence a reply. Always verify its content and format before reuse.

## Terminal and API

Use the existing account session in `STRATO_SESSION`. The following commands target the local server. Their JSON output contains your notes. Keep it private.

```sh
printf '%s\n' '{"mode":"manual"}' | strato memory mode
printf '%s\n' '{"kind":"topic","text":"I use Rocky Linux for StratoTensor"}' | strato memory save
strato memory list
STRATO_MEMORY=manual strato server generate < chat.json
```

The authenticated POST operations live under `/api/v1/memory/`. The CLI uses the same operation names. Pass an existing `id` to `save` to edit a note. Use `forget` with its `id` or `clear` with `{"confirm":true}`. Mode values are `off`, `manual` and `adaptive`. ChatML clients must send `X-Strato-Memory` matching the enabled mode on each generate or stream request. The CLI sets it from `STRATO_MEMORY`. Omitting it skips both reading and learning. Plain text generation never adds personal context. If the native service returns HTTP 400 before starting a response, the bridge tries the original request once without notes. After streaming starts, a context failure requires a shorter chat or a pause.
