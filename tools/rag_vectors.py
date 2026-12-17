# SPDX-License-Identifier: EUPL-1.2
"""Local word vectors for the optional RAG plugin. No executable model formats."""
from collections import Counter
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

MAX_BYTES = 8 * 1024**2
MAX_VALUES = 2_000_000
MAX_WORK = 12_000_000
WORD = re.compile(r"[^\W_]+")
# Original bilingual glossary. Each line is a separate axis, not a trained model.
GLOSSARY = """backup backups salvataggio salvataggi
restore recovery restorepoint ripristino ripristinare recuperare recupero
delete remove removal deletion eliminare eliminazione cancellare cancellazione rimuovere rimozione
upload uploading uploads caricare caricamento caricamenti
download downloading downloads scaricare scaricamento
archive archives archivio archivi
storage spazio archiviazione capacity capacità capienza
disk disks drive drives disco dischi
folder folders directories directory cartella cartelle
memory ram memoria
network networks networking rete reti
bandwidth throughput banda
latency delay latenza ritardo
energy energia
power watt potenza
temperature heat temperatura calore
security sicurezza
encryption encrypted encrypt cifratura cifrato cifrare crittografia
authentication authenticate autenticazione autenticarsi
login access signin ingresso accesso accedere
password passwords passphrase credenziali credentials
mfa totp otp
permissions permission privileges autorizzazioni permessi privilegi
owner owners ownership proprietario proprietari proprietà
user users utente utenti
administrator administrators admin admins amministratore amministratori
group groups gruppo gruppi
share sharing shared condivisione condividere condiviso condivisi
audit auditing tracciamento
expire expired expiration expiry scadenza scaduto scade
duration durata
limit limits quota quotas limite limiti
server servers host hosts
cluster clusters
processor processors cpu processore processori
gpu gpus accelerators accelerator acceleratore acceleratori
model models modello modelli
inference inferenza
training addestramento addestrare
weights pesi
compression compress compressed compressione compresso
quantization quantisation quantizzazione
benchmark benchmarks performance performances prestazioni rendimento
retrieval search searching ricerca cercare
index indexing indice indicizzazione
document documents documento documenti
spreadsheet spreadsheets foglio fogli
image images picture pictures photo photos immagine immagini foto
audio sound suono suoni
video videos filmati filmato
language languages lingua lingue
translation translate traduzione tradurre
question questions domanda domande
answer answers reply replies risposta risposte
chat chats conversation conversations conversazione conversazioni
library libraries libreria librerie biblioteca biblioteche
error errors errore errori
cost costs price prices costo costi prezzo prezzi
time tempo
dates calendario calendar
hours hour ore ora
days day giorni giorno
month months mesi mese
year years anni anno
scientist scientists researcher researchers scienziato scienziati ricercatore ricercatori
experiment experiments esperimento esperimenti
laboratory lab laboratories laboratorio laboratori
light luce
bright luminous luminoso luminosa brillanti brillante
star stars stella stelle
galaxy galaxies galassia galassie
telescope telescopes telescopio telescopi
planet planets pianeta pianeti
earth terra
moon luna
sun sole
water acqua
air aria
weather meteo
rain rainfall pioggia precipitazioni
wind vento
speed velocity velocità
distance distanza
height altitude altezza altitudine
city cities città
car cars automobile automobiles auto automobili vettura veicolo veicoli vehicle vehicles
station stations stazione stazioni
railway rail ferrovia ferroviaria
airport aeroporto
flight flights volo voli
travel journey viaggio viaggi
school schools scuola scuole
student students studente studenti
book books libro libri
author authors autore autori
meeting meetings riunione riunioni
office offices ufficio uffici
open opening apertura aperto
closed closing chiusura chiuso
schedule timetable orario orari"""


class Limit(ValueError):
    """Narrow the active selection rather than silently truncating results."""


class Unavailable(ValueError):
    """A configured vector model must pass verification on every use."""


def words(text):
    return WORD.findall(unicodedata.normalize("NFC", text).casefold())


def read_bytes(path):
    if not os.path.isabs(path):
        raise ValueError("absolute local file required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= MAX_BYTES:
            raise ValueError("invalid input file")
        data = stream.read(MAX_BYTES + 1)
        if len(data) != info.st_size:
            raise ValueError("input length changed")
        return data


def decode(raw):
    stream = io.BytesIO(raw)
    header = stream.readline(64)
    if not re.fullmatch(rb"[0-9]{1,5} [0-9]{1,3}\r?\n", header):
        raise ValueError("invalid vector header")
    size, dims = map(int, header.split())
    if not 1 <= size <= 50000 or not 2 <= dims <= 300 or size*dims > MAX_VALUES:
        raise ValueError("invalid model size")
    model = {}
    for _ in range(size):
        row = stream.readline(8193)
        if len(row) > 8192:
            raise ValueError("oversize vector row")
        fields = row.decode("utf-8").split()
        if len(fields) != dims+1:
            raise ValueError("wrong vector dimension")
        word = unicodedata.normalize("NFC", fields[0]).casefold()
        if len(word) > 64 or not WORD.fullmatch(word) or word in model:
            raise ValueError("invalid or duplicate word")
        values = [float(x) for x in fields[1:]]
        norm = math.hypot(*values)
        if not math.isfinite(norm) or norm < 1e-12:
            raise ValueError("invalid vector")
        model[word] = tuple(x/norm for x in values)
    if stream.read(1):
        raise ValueError("extra model rows")
    return model


def encoder():
    path = os.environ.get("STRATO_RAG_VECTORS", "")
    digest = os.environ.get("STRATO_RAG_SHA256", "")
    if path or digest:
        try:
            if not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("digest required")
            raw = read_bytes(path)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("wrong model digest")
            return Encoder(decode(raw), digest)
        except (ValueError, OSError, OverflowError) as exc:
            raise Unavailable("invalid local model") from exc
    concepts = {term: axis for axis, line in enumerate(GLOSSARY.splitlines()) for term in words(line)}
    return Encoder(concepts, "it-en-v1")


class Encoder:
    def __init__(self, model, identity):
        self.model = model
        self.identity = identity
        self.dims = 0 if identity == "it-en-v1" else len(next(iter(model.values())))
        self.remaining = MAX_WORK

    def vector(self, tokens):
        known = {w for w in tokens if w in self.model}
        if not known:
            return {}
        if self.dims:
            self.remaining -= self.dims * len(known)
            if self.remaining < 0:
                raise Limit("vector computation limit")
            rows = [self.model[w] for w in sorted(known)]
            values = dict(enumerate(map(math.fsum, zip(*rows))))
        else:
            values = {self.model[w]: 1.0 for w in known}
        norm = math.hypot(*values.values())
        return {k: v/norm for k, v in values.items()} if norm > 1e-12 else {}

    def similarity(self, query, text):
        tokens = words(text)
        high = 0.0
        # A long unrelated paragraph should not swamp a short relevant one.
        for start in range(0, len(tokens), 48):
            passage = self.vector(tokens[start:start+64])
            score = math.fsum(v*passage.get(k, 0) for k, v in query.items())
            high = max(high, score)
            if start+64 >= len(tokens):
                break
        return min(high, 1.0)


def fit(raw):
    """Positive pointwise mutual information from independent lines of a curated corpus."""
    if len(raw) > 2*1024**2 or b"\0" in raw:
        raise ValueError("invalid corpus")
    counts = Counter()
    samples = []
    for line in raw.decode("utf-8").splitlines():
        terms = sorted(set(words(line)))
        if len(terms) > 64 or any(len(w) > 64 for w in terms):
            raise ValueError("line too long")
        if len(terms) > 1:
            counts.update(terms)
            samples.append(terms)
            if len(samples) > 20000 or len(counts) > 50000:
                raise ValueError("corpus too large")
    n = len(samples)
    frequent = sorted((t for t, f in counts.items() if 2 <= f < n), key=lambda t: (-counts[t], t))
    contexts = frequent[:128]
    if len(contexts) < 2:
        raise ValueError("need several distinct contexts repeated across lines")
    axes = set(contexts)
    co = {w: Counter() for w in frequent[:4096]}
    budget = MAX_WORK
    for sample in samples:
        present = axes.intersection(sample)
        budget -= len(sample)*len(present)
        if budget < 0:
            raise ValueError("training budget")
        for w in sample:
            if w in co:
                co[w].update(present-{w})
    rows = []
    for w, frequencies in co.items():
        vec = [max(0., math.log2(count*n/(counts[w]*counts[c]))) if (count := frequencies[c]) else 0.
               for c in contexts]
        if any(vec):
            rows.append(w+" "+" ".join(format(v,".6g") for v in vec))
    data = (f"{len(rows)} {len(contexts)}\n"+"\n".join(rows)+"\n").encode()
    if len(data) > MAX_BYTES:
        raise ValueError("model too large")
    decode(data)
    return data


def main(args):
    if len(args) == 3 and args[0] == "fit":
        raw = fit(read_bytes(args[1]))
        output = Path(args[2])
        if not output.is_absolute():
            raise ValueError("absolute output required")
        with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(raw)
    elif len(args) == 2 and args[0] == "check":
        raw = read_bytes(args[1])
    else:
        raise ValueError("use fit CORPUS NEW_MODEL or check MODEL")
    model = decode(raw)
    print(json.dumps(dict(words=len(model), dimensions=len(next(iter(model.values()))),
                          sha256=hashlib.sha256(raw).hexdigest())))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, OverflowError) as exc:
        sys.exit(f"Vector operation rejected ({type(exc).__name__}). Check paths, corpus and vector limits.")
