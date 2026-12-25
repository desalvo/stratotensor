# SPDX-License-Identifier: EUPL-1.2
"""Route one current Studio question locally. Never accept model tool calls."""
from html.parser import HTMLParser
import json
import os
import stat
import re
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from knowledge_web import ProviderFailure, checked_url, credential_url, fetch_page

DDG = "https://html.duckduckgo.com/html/"
META = ("searxng","google","bing")
ENGINES = ("duckduckgo","brave","wikipedia",*META)
OPTIONS = dict(internal=False,engine="duckduckgo", fallbacks=[], endpoint="", weather=True, sites=True, links=True, disabled=[])
URL = re.compile(r"""https?://[^\s<>"']+""", re.I)
OFFLINE = re.compile(
    r"\b(?:offline|senza (?:fare |usare |consultare |cercare (?:su )?)?(?:il |la )?(?:web|internet|rete|ricerche|fonti esterne)|"
    r"non (?:fare (?:una ricerca|ricerche)|cercare|navigare|consultare|aprire|usare (?:il )?(?:web|internet|la rete))|"
    r"(?:do not|don['’]t|never) (?:browse|search|look up|open|use (?:the )?(?:web|internet))|"
    r"(?:no|without|without using) (?:the )?(?:web|internet|search|browsing|external sources)|"
    r"(?:solo|soltanto) (?:i |le |gli |il )?(?:documenti|allegati|testo|fonti locali)|"
    r"only (?:my |the )?(?:documents|attachments|files|provided text))\b")
PRIVATE = re.compile(
    r"@|(?:\d{1,3}\.){3}\d{1,3}|\d{8,}|[\w-]{32,}|[A-Za-z0-9_-]{18,}\.[A-Za-z0-9_-]{10,}|"
    r"\b(?:password|passwd|secret|segreto|credenziali|token di accesso|bearer|access token|api[ _-]?key|"
    r"chiave (?:privata|api)|private key|codice fiscale|iban|otp|localhost|intranet|confidential|riservato|"
    r"my|our|mine|mio|mia|miei|mie|nostr[oaie]|personale|personal|privat[oaie]|private|"
    r"questa (?:chat|conversazione|email)|this (?:chat|conversation|email)|"
    r"(?:last|previous|earlier) (?:chat|conversation|message|email|reply|question|answer)|"
    r"(?:ultim[oaie]|precedent[ei]) (?:chat|conversazion[ei]|messaggi?o?|email|rispost[ae]|domand[ae])|"
    r"allegat[oi]|attachments?|cronologia|history of (?:this|the) chat|inbox|rubrica|"
    r"ho (?:detto|chiesto|scritto|ricevuto|inviato)|i (?:said|asked|wrote|sent|received)|"
    r"(?:did|have) (?:i|we) (?:say|ask|send|receive|discuss|write)|mi hai (?:detto|risposto|scritto))\b|"
    r"\.(?:local|lan|internal|corp)\b")
LOCAL = re.compile(
    r"^(?:per favore[, ]+|please )?(?:traduc\w*|riscrivi|correggi|riformula|riassumi|scrivi|componi|"
    r"translate|rewrite|proofread|summari[sz]e|write|compose|debug|format|calcola|calculate)\b")
ASK = re.compile(
    r"\b(?:cerca(?:mi)?|fai una ricerca|ricerca (?:su|in|online)|trova(?:mi)?|controlla (?:online|su)|verifica (?:su|online)|"
    r"fonti (?:ufficiali|online|aggiornate)|con (?:le )?fonti|su internet|sul web|search|browse|look up|"
    r"find|check online|online|cite (?:your )?sources|with sources|official (?:site|documentation))\b")
FRESH = re.compile(
    r"\b(?:oggi|domani|ieri|stasera|adesso|attual[ei]|attualmente|più recent[ei]|ultima ora|ultim[oaie]|"
    r"aggiornat[aoie]|novità|notizie|in tempo reale|questa settimana|questo mese|meteo|previsioni del tempo|"
    r"che tempo (?:fa|farà)|quanto costa|prezz[io]|quotazion[ei]|tasso di cambio|orari|scioper[oi]|"
    r"risultat[oi] (?:di|del|della)|classifica|chi (?:ha vinto|è (?:il |la )?(?:presidente|premier|sindaco|ceo))|"
    r"quando (?:esce|uscirà|apre|chiude)|dove (?:comprare|acquistare|trovo)|documentazione ufficiale|"
    r"nuov[ae] (?:version[ei]|release)|versione (?:stabile|disponibile)|quando (?:è stato rilasciato|scade)|"
    r"uscita di|è disponibile|è uscito|quotazioni|arrivi|partenze|traffico|biglietti|temperatur[ae] a|"
    r"comunicato ufficiale|sito ufficiale|articoli scientifici|studi recenti|fonti attendibili|a che ora|"
    r"today|tomorrow|yesterday|tonight|current(?:ly)?|latest|newest|recent(?:ly)?|up[ -]to[ -]date|right now|"
    r"this (?:week|month|year)|news|weather|forecast|prices?|how much does .{1,60} cost|exchange rate|"
    r"temperature in|is .{1,50} available|flight status|tickets|opening hours|release date|stable version|release notes|published research|who won|who is (?:the )?(?:president|ceo|mayor)|where to buy|live scores?)\b")
STOP = set(("mi puoi potresti per favore dimmi spiegami quale qual quali cosa quanto quando dove perché "
            "come che chi del dello della dell delle degli dei sulla sul su nel di in da al alla un una le la gli lo il "
            "cerca cercami trova trovami verifica online web internet con fonti dammi mostra "
            "please tell me can could you what which when where how is are do does for the an and a of in on "
            "look up search browse find with sources").split())


def plan(question, policy):
    """Return local, blocked, direct URLs, or a short bag of public search terms."""
    q = question.strip()
    text = q.casefold().replace("’", "'")
    if not q or OFFLINE.search(text):
        return "local", []
    if "~~~" in q or "```" in q or "<|" in q:
        return "local", []
    urls = [v.rstrip(".,;:!?)]}") for v in URL.findall(q)]
    explicit = ASK.search(text)
    if re.search(r"\b(?:ricorda|ricordati|remember|mi chiamo|my name is|preferisco|i prefer)\b",text) and not explicit:
        return "local", []
    if LOCAL.search(text) and not (urls and text.startswith(("riassumi", "summari"))):
        # Quoted prompts, translation and code are not search instructions.
        if not re.search(r"\b(?:con (?:le )?fonti|with sources|using web sources|cercando online)\b",text):
            return "local", []
    if urls:
        # A supplied URL is never sent as a query to a third party.
        if PRIVATE.search(URL.sub("", text)) or any(credential_url(url) for url in urls):
            return "blocked", []
        return "direct", list(dict.fromkeys(urls))[:3]
    if PRIVATE.search(text) or len(q) > 512 or not q.isprintable():
        return ("blocked" if explicit or FRESH.search(text) else "local"), []
    for name in policy.plugins:
        match = re.search(r"\b"+re.escape(name)+r"\s*:\s*([^\s<>]+)", q, re.I)
        if match:
            return "direct", [policy.target(name, match[1].rstrip(".,;)"))]
    repo = re.search(r"(?<![\w./])([a-z][\w.-]{0,38}/[\w.-]{1,100})(?![\w/])", q, re.I)
    if repo and re.search(r"\b(?:github|repository|repo|releases?|tags?|version[ei]?)\b", text):
        suffix = "/releases" if re.search(r"\b(?:releases?|version[ei]?|tags?)\b", text) else ""
        return "direct", [policy.target("GitHub", repo[1].rstrip(".")+suffix)]
    if not explicit and not FRESH.search(text):
        return "local", []
    if re.search(r"[/\\={}@]|://|\b(?:dropbox|allegat[oi]|attachments?|documenti personali)\b", text):
        return "blocked", []
    words = [w for w in re.findall(r"\w+(?:[.+#-]\w+)*[+#]*", q)
             if w.casefold() not in STOP and (len(w)>1 or w.isdecimal() or w.isupper())]
    # Short follow-ups have no independently usable public subject. Never
    # expand them from chat history, even when they mention a recent date.
    if not any(len(w) > 1 and not FRESH.fullmatch(w.casefold()) for w in words):
        if not re.search(r"\b(?:meteo|notizie|weather|news)\b",text):
            return "local", []
    terms = " ".join(words[:16])[:160]
    return ("discover", terms) if terms else ("blocked", [])


class ResultLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag != "a" or len(self.urls) >= 20:
            return
        a = dict(attrs)
        if "result__a" not in (a.get("class") or "").split():
            return
        href = a.get("href") or ""
        try:
            u = urlsplit(href)
            if u.path == "/l/" and u.hostname in (None, "duckduckgo.com", "html.duckduckgo.com"):
                href = parse_qs(u.query, max_num_fields=16).get("uddg", [""])[0]
            self.urls.append(href)
        except ValueError:
            pass


def brave_key():
    # Server-only file outside Studio settings, exports and chat storage.
    path="/etc/stratotensor-brave.key"
    flags=os.O_RDONLY | getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0)
    with os.fdopen(os.open(path,flags),"rb") as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o037 or info.st_size>258:
            raise ValueError("invalid Brave key file")
        return f.read(259).decode("ascii").strip()


class LocalFilter(ValueError):
    """Local routing result, never derived from a remote error string."""
    def __init__(self, *, engine_blocked=False):
        self.reason="blocked" if engine_blocked else "filtered"
        super().__init__("local search filter")


def discover(policy, terms, *, engine=None, language="en"):
    """Only links from the search engine. Read the underlying pages separately."""
    engine=engine or policy.engine
    if engine=="off":
        return []
    if engine in META or engine=="brave":
        if engine=="brave":
            url="https://api.search.brave.com/res/v1/web/search?"+urlencode(dict(q=terms,count=10))
            checked_url(url,policy)
            raw=fetch_page(url,policy,search_media="application/json",brave_token=brave_key())[0]
            data=json.loads(raw)["web"]
        elif policy.internal:
            from internal_search import invoke
            if engine not in ("google","bing") or engine not in policy.providers:
                raise ValueError("internal engine not enabled")
            domain="www.google.com" if engine=="google" else "www.bing.com"
            if domain not in policy:
                raise LocalFilter(engine_blocked=True)
            try:
                data=invoke({"engine":engine,"terms":terms})
            except TimeoutError:
                raise
            except (OSError,ValueError) as exc:
                raise ProviderFailure("internal") from exc
            if "reason" in data:
                raise ProviderFailure(data["reason"])
        else:
            params=dict(q=terms,format="json")
            if engine!="searxng":
                params["engines"]=engine
            url=policy.endpoint+"?"+urlencode(params)
            data=json.loads(fetch_page(url,policy,search_media="application/json")[0])
        rows=data["results"]
        if not isinstance(rows,list):
            raise ValueError("invalid results")
        links=[row.get("url") for row in rows[:20] if isinstance(row,dict)
               and (engine not in ("google","bing") or row.get("engine")==engine)]
    elif engine=="wikipedia":
        site="https://"+("it" if language=="it" else "en")+".wikipedia.org"
        url=site+"/w/rest.php/v1/search/page?"+urlencode(dict(q=terms,limit=5))
        rows=json.loads(fetch_page(url,policy,search_media="application/json")[0])["pages"]
        if not isinstance(rows,list):
            raise ValueError("invalid pages")
        links=[site+"/wiki/"+quote(row["key"],safe="") for row in rows[:5]
               if isinstance(row,dict) and isinstance(row.get("key"),str) and 0<len(row["key"])<=256
               and row["key"] not in (".","..")]
    elif engine=="duckduckgo":
        raw = fetch_page(DDG + "?" + urlencode(dict(q=terms)), policy, search_media="text/html")[0]
        parser = ResultLinks()
        parser.feed(raw.decode("utf-8"))
        parser.close()
        links = parser.urls
    else:
        raise ValueError("unknown engine")
    urls = []
    for link in links:
        try:
            url = checked_url(link, policy)
            if url not in urls and urlsplit(url).hostname not in ("duckduckgo.com","html.duckduckgo.com"):
                urls.append(url)
        except ValueError:
            continue
    if not urls and links and engine in ("google","bing") and policy.internal:
        raise LocalFilter()
    return urls[:5]
