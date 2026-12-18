# External text chat · Chat testuale esterna

## English

Start Studio with inference enabled. Use its control port (default 8765), including when Studio runs without a browser. The private decoder port and the standalone C++ worker do not expose this interface. For a remote server, run the SSH command below on the client and leave the tunnel open. Keep both services bound to loopback. Browser frontends on other origins need their own server-side connector. Never ship a shared secret in browser code.

In accounts mode, use a session token from POST /api/v1/account/login with the Studio credentials (JSON fields name and password, plus any required second factor). In single-operator mode use the Studio client token. Never send the reference worker token. The examples read the client credential from STRATO_SESSION. Replace the model alias with the name returned by GET /api/tags if needed.

## Italiano

Avvia Studio con inferenza abilitata. Usa la porta di controllo (predefinita 8765) anche se il browser è chiuso. L’interfaccia si trova sul server Studio. La porta privata del decoder e il worker C++ autonomo non espongono queste rotte. Per collegarti da remoto tieni aperto il tunnel SSH sul client. Lascia i servizi su loopback. Un frontend su un’origine diversa deve passare dal proprio backend. Non inserire un segreto condiviso nel codice del browser.

Con gli account attivi usa il token di sessione restituito da POST /api/v1/account/login con le credenziali Studio (campi JSON name e password ed eventuale secondo fattore). In modalità operatore usa il token client Studio. Non inviare il token del worker. Gli esempi leggono la credenziale client da STRATO_SESSION.

```sh
ssh -N -L 8765:127.0.0.1:8765 user@server
```

```sh
base=http://127.0.0.1:8765
curl -fsS -H "Authorization: Bearer $STRATO_SESSION" "$base/api/tags"
curl -sS -N -H "Authorization: Bearer $STRATO_SESSION" \
  -H 'Content-Type: application/json' "$base/api/chat" \
  -d '{"model":"stratotensor:latest","messages":[{"role":"user","content":"Ciao!"}],"options":{"num_predict":64}}'
```

## Python · JSON

```python
import json, os, urllib.request

history = [{"role": "user", "content": "What is a tensor?"}]
def turn(messages):
    data = {"model": "stratotensor", "messages": messages, "stream": False}
    req = urllib.request.Request("http://127.0.0.1:8765/api/chat",
        json.dumps(data).encode(), {"Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ["STRATO_SESSION"]})
    with urllib.request.urlopen(req, timeout=250) as response:
        return json.load(response)["message"]

history.append(turn(history))
history.append({"role": "user", "content": "Give a short example."})
print(turn(history)["content"])
```

## Contract · Contratto

| API | English | Italiano |
|---|---|---|
| GET /api/tags, POST /api/show | Configured alias and text capability only. Send model in the POST body. | Alias configurato e capacità testuale. Invia model nel corpo POST. |
| POST /api/chat | Optional system, alternating user and assistant, last user. Up to 32 turns including default system. | Sistema opzionale, poi user e assistant alternati, ultimo user. Fino a 32 turni incluso il sistema predefinito. |
| POST /api/generate | prompt with optional system, using the same chat template. Read response instead of message.content. | prompt con system opzionale, stesso modello di conversazione. Leggi response al posto di message.content. |
| stream | Default NDJSON. Append deltas until done=true. Treat error or premature EOF as failure. Set false for JSON. | NDJSON predefinito. Concatena gli incrementi fino a done=true. Un errore o EOF anticipato indica un fallimento. Usa false per JSON. |
| options | Greedy temperature 0. num_predict 1–256, default 64. Prompt plus budget must fit context. | Decodifica greedy a temperatura 0. num_predict da 1 a 256, predefinito 64. Prompt e budget devono entrare nel contesto. |
| Limits | JSON with Content-Length up to 128 KiB. No tools, images, schemas, sampling or model management. | JSON con Content-Length fino a 128 KiB. Esclusi strumenti, immagini, schemi, campionamento e gestione modelli. |
| Privacy | Managed answers follow Studio storage rules. X-Strato-Memory must match enabled manual or adaptive mode. Omit for no recall or learning. | Le risposte seguono le regole di archiviazione Studio. X-Strato-Memory deve corrispondere alla modalità manual o adaptive abilitata. Omettilo per escludere richiamo e apprendimento. |
| Errors | 400 invalid input, 401 authentication, 404 unknown alias or disabled bridge, 429 busy, 503 worker unavailable. | 400 input errato, 401 autenticazione, 404 alias sconosciuto o servizio disabilitato, 429 occupato, 503 worker indisponibile. |

[Ollama chat format](https://docs.ollama.com/api/chat) · [Streaming](https://docs.ollama.com/api/streaming)
