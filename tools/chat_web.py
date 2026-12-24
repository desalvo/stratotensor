# SPDX-License-Identifier: EUPL-1.2
"""One authenticated Studio web operation per isolated process."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urljoin, urlsplit, urlunsplit

from chat_search import OPTIONS, discover, plan
from knowledge_web import checked_url, fetch_page, hosts

DEFAULT = dict(enabled=True, allow="", deny="", seeds=[], plugins={
    "GitHub": "https://github.com/{path}",
    "GitHubRaw": "https://raw.githubusercontent.com/{path}",
    "Dropbox": "https://www.dropbox.com/{path}",
})


class Policy:
    def __init__(self, config):
        if not isinstance(config, dict) or set(config) not in (set(DEFAULT), set(DEFAULT) | {"search"}) or type(config["enabled"]) is not bool:
            raise ValueError("settings")
        self.enabled = config["enabled"]
        self.allow, self.deny = hosts(config["allow"]), hosts(config["deny"])
        self.plugins, self.seeds = config["plugins"], config["seeds"]
        if not isinstance(self.plugins, dict) or len(self.plugins)>16 or not isinstance(self.seeds,list) or len(self.seeds)>6:
            raise ValueError("limits")
        options = config.get("search", OPTIONS)
        if (not isinstance(options, dict) or set(options) != set(OPTIONS)
                or options["engine"] not in ("duckduckgo", "searxng", "off")
                or type(options["sites"]) is not bool or type(options["links"]) is not bool
                or not isinstance(options["disabled"], list) or len(options["disabled"]) > 16
                or any(k not in self.plugins for k in options["disabled"])
                or not isinstance(options["endpoint"], str)):
            raise ValueError("search settings")
        self.engine, self.endpoint = options["engine"], options["endpoint"]
        if self.endpoint or self.engine == "searxng":
            host = urlsplit(self.endpoint).hostname
            checked_url(self.endpoint, {host})
            if not self.endpoint.startswith("https://") or "?" in self.endpoint or "#" in self.endpoint:
                raise ValueError("search endpoint")
        self.disabled = set(options["disabled"])
        self.sites, self.links = options["sites"], options["links"]
        blocked = set(self.deny)
        self.plugin_hosts = set()
        for key, value in self.plugins.items():
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,30}",key) or not isinstance(value,str) or not value.endswith("/{path}"):
                raise ValueError("plugin")
            url = value[:-6]
            checked_url(url, {urlsplit(url).hostname})
            if not url.startswith("https://") or "?" in url or "#" in url:
                raise ValueError("plugin base")
            domain = urlsplit(url).hostname
            domains = {domain}
            if domain == "www.dropbox.com":
                domains.update(("dropbox.com", "dropboxusercontent.com"))
            self.plugin_hosts.update(domains)
            if key in self.disabled:
                blocked.update(domains)
        self.deny = frozenset(blocked)
        for url in self.seeds:
            if not isinstance(url,str):
                raise ValueError("seed")
            checked_url(url,{urlsplit(url).hostname})

    def __contains__(self, host):
        def match(items):
            return any(host==x or host.endswith("."+x) for x in items)
        return self.enabled and not match(self.deny) and (not self.allow or match(self.allow))

    def target(self, source, value):
        if source:
            if source not in self.plugins or source in self.disabled:
                raise ValueError("plugin")
            value = self.plugins[source][:-6]+value.lstrip("/")
            if source=="Dropbox":
                u=urlsplit(value)
                query=[v for v in u.query.split("&") if v and not v.startswith(("dl=","raw="))]
                value=urlunsplit(u._replace(query="&".join(query+["raw=1"])))
        url = checked_url(value, self)
        host = urlsplit(url).hostname
        if not source and not self.links and not any(host == h or host.endswith("."+h) for h in self.plugin_hosts):
            raise ValueError("direct links disabled")
        if not source and host in ("www.dropbox.com", "dropbox.com") and self.plugins.get("Dropbox")=="https://www.dropbox.com/{path}":
            u = urlsplit(url)
            return self.target("Dropbox",u.path+("?" + u.query if u.query else ""))
        return url


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]

    def handle_starttag(self, tag, attrs):
        if tag=="a" and len(self.links)<256:
            href=dict(attrs).get("href")
            if href and len(href)<2048:
                self.links.append(href)


def page(url,policy):
    try:
        text, _, final=fetch_page(url,policy)
        links=Links()
        if getattr(text,"original",None) and text.original!=text:
            links.feed(text.original.decode("utf8"))
        return final, text.decode("utf8"), links.links
    except (ValueError,OSError,http.client.HTTPException,RecursionError):
        return None


def search(policy, source, target, query, *, urls=None, direct=False):
    if not policy.enabled or not all(isinstance(v,str) for v in (source,target,query)) or len(query)>16000:
        raise ValueError("web disabled or invalid")
    words=set(re.findall(r"\w{2,}",query.casefold())[:48])
    # A generic term on an unrelated starting page must not suppress discovery.
    generic = {"latest","today","news","oggi","domani","notizie","ultima","ultime","ultimo",
               "release","version","versione","current","recent","recenti","prezzi","price"}
    topics = words - generic or words

    def score(line):
        found = words.intersection(re.findall(r"\w{2,}",line.casefold()))
        return len(found) if topics.intersection(found) else 0
    initial = urls if urls is not None else ([policy.target(source,target)] if target or source else
                                             (policy.seeds if policy.sites else []))
    if not initial:
        raise ValueError("enter URL or configure seeds")
    results={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        def read(urls):
            for item in pool.map(lambda url:page(url,policy),urls):
                if item:
                    url,body,links=item
                    results[url]=(body,links)
        read(initial)
        # Only follow relevant same-origin links on administrator-selected seeds.
        if urls is None and not target and not source:
            candidates={}
            for url,(_,links) in results.items():
                for href in links:
                    try:
                        child=checked_url(urljoin(url,href),policy)
                        if child not in results and urlsplit(child).netloc==urlsplit(url).netloc and score(href):
                            candidates[child]=score(href)
                    except ValueError:
                        continue
            read(sorted(candidates,key=candidates.get,reverse=True)[:6])
    hits=[]
    for url,(body,_) in results.items():
        body=" ".join(body.split()).replace("<|","< |")
        passages=[body[i:i+480] for i in range(0,len(body),400)]
        if passages:
            best=max(passages,key=score)
            if direct or target or score(best):
                hits.append(dict(url=url,text=best,score=score(best)))
    return sorted(hits,key=lambda h:-h["score"])[:3]


def automatic(policy, question):
    if not isinstance(question, str) or len(question)>16000:
        raise ValueError("question")
    if not policy.enabled:
        return dict(status="disabled", hits=[])
    try:
        mode, value = plan(question, policy)
        if mode in ("local", "blocked"):
            return dict(status=mode, hits=[])
        if mode == "direct":
            urls = []
            for link in value:
                try:
                    urls.append(policy.target("", link))
                except ValueError:
                    continue
            if not urls:
                return dict(status="blocked", hits=[])
            hits = search(policy, "", "", question, urls=urls, direct=True)
        else:
            # Prefer operator-selected sites. Never send their content or
            # addresses to a public discovery engine.
            hits = search(policy, "", "", value) if policy.sites and policy.seeds else []
            if not hits and policy.engine != "off":
                urls = discover(policy, value)
                if urls:
                    hits = search(policy, "", "", value, urls=urls)
        return dict(status="found" if hits else "empty", hits=hits)
    except (ValueError, KeyError, TypeError, RecursionError, OSError, http.client.HTTPException):
        return dict(status="unavailable", hits=[])


def run(store,data):
    path=store/"chat-web.json"
    if data["action"]=="web-save":
        cfg=data["config"]
        Policy(cfg)
        raw=json.dumps(cfg)
        if len(raw)>16384:
            raise ValueError("settings too large")
        with tempfile.NamedTemporaryFile(mode="w",dir=store,delete=False) as f:
            f.write(raw)
        os.replace(f.name,path)
    cfg=json.loads(path.read_text()) if path.exists() else DEFAULT
    policy=Policy(cfg)
    if data["action"]=="web-auto":
        return automatic(policy, data["query"])
    if data["action"]=="web-search":
        return dict(hits=search(policy,data["source"],data["target"],data["query"]))
    if data["action"]=="web-list":
        return dict(enabled=policy.enabled,plugins=[k for k in policy.plugins if k not in policy.disabled],seeded=bool(policy.sites and policy.seeds),engine=policy.engine)
    return {**cfg, "search": cfg.get("search", OPTIONS)}


if __name__=="__main__":
    try:
        print(json.dumps(dict(ok=True,data=run(Path(sys.argv[1]),json.load(sys.stdin)))))
    except (KeyError,ValueError,TypeError,OSError,RecursionError):
        print('{"ok":false}')
