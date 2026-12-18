# SPDX-License-Identifier: EUPL-1.2
"""Account-owned preferences. The authenticated caller owns the transaction."""
import re
import secrets
import unicodedata

LIMIT = 64
MODES = ("off", "manual", "adaptive")
DDL = """
CREATE TABLE IF NOT EXISTS memory_profiles(
 uid INTEGER PRIMARY KEY REFERENCES accounts ON DELETE CASCADE,
 mode TEXT NOT NULL CHECK(mode IN ('off','manual','adaptive')), revision TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memories(
 id TEXT PRIMARY KEY, uid INTEGER NOT NULL REFERENCES memory_profiles ON DELETE CASCADE,
 text TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('preference','topic')),
 slot TEXT, confirmations INTEGER NOT NULL CHECK(confirmations BETWEEN 1 AND 999),
 updated INTEGER NOT NULL, UNIQUE(uid,slot), UNIQUE(uid,text));
"""
# Guard against common accidental disclosures. No general secret detection.
UNSUITABLE = re.compile(
    r"<\||\|>|https?://|@|\d{7}|[a-z0-9_-]{32}|"
    r"\b(password|passphrase|pin|otp|totp|segreto|secret|token|credenzial\w*|"
    r"chiave privata|api[ _-]?key|private key|iban|codice fiscale|bearer)\b", re.I)
LANGUAGE = re.compile(r"(italiano|italian|inglese|english|francese|french|tedesco|german|spagnolo|spanish)", re.I)
STYLE = re.compile(r"(?:risposte (?:brevi|concise|dettagliate|lunghe|sintetiche)|"
                   r"(?:short|concise|detailed|long|brief) (?:answers|replies|responses))", re.I)
STOP = set("the that this and for with from are how what about you your can could would please "
           "che per con una come del dei della degli delle nel sul gli alla cosa sono quale quali "
           "preferisco prefer ricorda remember".split())


def clean(value):
    if not isinstance(value, str) or len(value) > 160:
        raise ValueError("invalid memory")
    text = unicodedata.normalize("NFC", value).strip()
    if (not text or len(text.encode()) > 240 or UNSUITABLE.search(text)
            or any(unicodedata.category(c).startswith("C") or c in "\u2028\u2029" for c in value)):
        raise ValueError("invalid memory")
    return " ".join(text.split())


def candidate(question):
    """Recognize a single direct declaration. Never mine history, replies or documents."""
    try:
        text = clean(question).rstrip(".").strip()
    except ValueError:
        return None
    if not text or re.search(r'[?!;]|[.]\s', text):
        return None
    explicit = re.fullmatch(r"(?:ricorda(?:ti)? che|remember that) (.+)", text, re.I)
    if explicit:
        text = explicit[1]
    if re.fullmatch(r"(?:mi chiamo|my name is) [^\W\d_]+(?:[ '’-][^\W\d_]+){0,3}", text, re.I):
        return "name", "preference", text
    match = re.fullmatch(r"(?:preferisco|i prefer) (.+)", text, re.I)
    if match:
        choice = match[1]
        if LANGUAGE.fullmatch(re.sub(r"^(?:l['’]|(?:le )?risposte in |(?:answers|replies|responses) in )",
                                     "", choice, flags=re.I)):
            return "language", "preference", text
        if STYLE.fullmatch(choice):
            return "style", "preference", text
    if match or explicit:
        return "topic", "topic", text
    return None


def terms(text):
    return {w for w in re.findall(r"[^\W_]+", text.casefold()) if len(w) >= 3} - STOP


# Names need a direct request. A mention, quotation or a negative instruction
# must not inject an unrelated identity into the final user turn.
NAME_REQUEST = re.compile(
    r"(?:(?:please|per favore)[, ]+)?"
    r"(?:what(?: is|['’]s) my name|do you (?:know|remember) my name|"
    r"(?:say|tell me|repeat|use|write) my name|"
    r"come mi chiamo|qual (?:è|e['’]) il mio nome|(?:sai|ricordi) come mi chiamo|"
    r"(?:sai|ricordi|dimmi|ripeti|usa|scrivi) il mio nome)"
    r"[?.!, ]*(?:(?:reply|respond|answer) (?:with )?(?:only|just) (?:my |the )?name|"
    r"rispondi solo (?:con )?(?:il )?(?:mio )?nome|please|per favore)?[?.! ]*", re.I)
NO_PROFILE = re.compile(
    r"\b(?:(?:do not|don['’]t) (?:use|read|save)(?: my| any| personal| saved)* (?:memory|memories|profile|notes)|"
    r"(?:without|ignore)(?: my| any| personal| saved)* (?:memory|memories|profile|notes)|"
    r"(?:non (?:usare|leggere|salvare)|senza(?: usare)?|ignora)(?: la| le| il| mia| mie| mio)* "
    r"(?:memoria|memorie|profilo|note))\b", re.I)


def rank(rows, query):
    words = terms(query)
    change = candidate(query)
    request_name = NAME_REQUEST.fullmatch(" ".join(query.split()))
    ranked = []
    for row in rows:
        # A manual edit clears the slot but can retain a recognizable introduction.
        saved = candidate(row["text"]) if not row["slot"] else None
        slot = row["slot"] or (saved[0] if saved else None)
        if slot == "name" and not request_name:
            continue
        if change and change[0] != "topic" and slot == change[0]:
            continue  # Omit the previous preference during a correction.
        overlap = len(words & terms(row["text"]))
        if row["kind"] == "topic" and not overlap:
            continue
        score = (slot == "name", overlap, min(row["confirmations"], 5), row["updated"], row["id"])
        ranked.append((score, row["text"]))
    selected, budget = [], 240
    for _, text in sorted(ranked, reverse=True):
        if len(text.encode()) <= budget:
            selected.append(text)
            budget -= len(text.encode())
            if len(selected) == 3:
                break
    return selected


def profile(db, uid):
    row = db.execute("SELECT mode,revision FROM memory_profiles WHERE uid=?", (uid,)).fetchone()
    return tuple(row) if row else ("off", "")


def bump(db, uid, mode):
    db.execute("""INSERT INTO memory_profiles VALUES(?,?,?) ON CONFLICT(uid)
                   DO UPDATE SET mode=excluded.mode,revision=excluded.revision""",
               (uid, mode, secrets.token_hex(16)))


def full(db, uid):
    return db.execute("SELECT count(*) FROM memories WHERE uid=?", (uid,)).fetchone()[0] >= LIMIT


def learn(db, uid, revision, question, now):
    # A pause, edit or deletion during inference invalidates an in-flight write.
    if not revision or profile(db, uid) != ("adaptive", revision) or NO_PROFILE.search(" ".join(question.split())):
        return None
    choice = candidate(question)
    if not choice:
        return None
    slot, kind, text = choice
    if slot == "topic":
        slot = "topic-" + text.casefold()
    previous = db.execute("SELECT id,text FROM memories WHERE uid=? AND slot=?", (uid, slot)).fetchone()
    if db.execute("SELECT 1 FROM memories WHERE uid=? AND text=? AND slot IS NOT ?",
                  (uid, text, slot)).fetchone():
        return None
    if previous:
        repeat = previous["text"].casefold() == text.casefold()
        db.execute("""UPDATE memories SET text=?,updated=?,confirmations=
                   CASE WHEN ? THEN min(999,confirmations+1) ELSE 1 END WHERE uid=? AND id=?""",
                   (text, now, repeat, uid, previous["id"]))
        event = "confirmed" if repeat else "updated"
    else:
        if full(db, uid):
            return "full"
        db.execute("INSERT INTO memories VALUES(?,?,?,?,?,1,?)",
                   (secrets.token_hex(16), uid, text, kind, slot, now))
        event = "saved"
    bump(db, uid, "adaptive")
    return event


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value):
        raise ValueError("invalid memory id")
    return value


def handle(db, uid, op, data, now):
    from accounts import Denied, fields, one
    mode, revision = profile(db, uid)
    if op == "recall":  # Internal only. The client cannot provide a uid, revision or list of notes.
        fields(data, ("query", "mode"))
        if not isinstance(data["query"], str) or len(data["query"].encode()) > 16384:
            raise ValueError("invalid query")
        if mode == "off" or data["mode"] != mode or NO_PROFILE.search(" ".join(data["query"].split())):
            return {"notes": []}
        rows = db.execute("SELECT * FROM memories WHERE uid=?", (uid,))
        return {"notes": rank(rows, data["query"]), "learn": revision if mode == "adaptive" else ""}
    if op == "mode":
        fields(data, ("mode",))
        if data["mode"] not in MODES:
            raise ValueError("invalid mode")
        mode = data["mode"]
    elif op == "save":
        fields(data, ("text", "kind"), ("id",))
        text, kind = clean(data["text"]), data["kind"]
        if kind not in ("preference", "topic"):
            raise ValueError("invalid kind")
        if "id" in data:
            ident = identifier(data["id"])
            one(db, "SELECT id FROM memories WHERE uid=? AND id=?", (uid, ident))
            # Editing a learned note makes it manual.
            db.execute("UPDATE memories SET text=?,kind=?,updated=?,slot=NULL,confirmations=1 WHERE uid=? AND id=?",
                       (text, kind, now, uid, ident))
        else:
            if full(db, uid):
                raise Denied("quota")
            if not revision:
                bump(db, uid, mode)
            db.execute("INSERT INTO memories VALUES(?,?,?,?,NULL,1,?)",
                       (secrets.token_hex(16), uid, text, kind, now))
    elif op == "forget":
        fields(data, ("id",))
        if not db.execute("DELETE FROM memories WHERE uid=? AND id=?", (uid, identifier(data["id"]))).rowcount:
            raise Denied("missing")
    elif op == "clear":
        fields(data, ("confirm",))
        if data["confirm"] is not True:
            raise ValueError("confirmation required")
        db.execute("DELETE FROM memories WHERE uid=?", (uid,))
        mode = "off"
    elif op == "list":
        fields(data)
    else:
        raise Denied()
    if op != "list":
        bump(db, uid, mode)
    rows = db.execute("""SELECT id,text,kind,slot IS NOT NULL AS learned,confirmations,updated
                         FROM memories WHERE uid=? ORDER BY updated DESC,rowid DESC""", (uid,))
    return {"mode": mode, "limit": LIMIT, "items": [dict(row) for row in rows]}
