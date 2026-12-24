#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Bounded explicit retrieval of reviewed public HTTP(S) pages; no browser,
scripts, proxies, credentials, cookies, crawling, or implicit RAG fetch."""
import argparse
import hashlib
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import re
import signal
import socket
import sqlite3
import ssl
import sys
from urllib.parse import unquote_plus, urlsplit, urljoin, urlunsplit

from knowledge_index import KnowledgeIndex, MAX_SOURCE, decode, checked_id, checked_name

MAX_WIRE = 2 * 1024 * 1024
MAX_REDIRECTS = 3
DOCUMENT_MEDIA = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.oasis.opendocument.text": "odt",
    "application/vnd.oasis.opendocument.presentation": "odp",
    "application/vnd.oasis.opendocument.spreadsheet": "ods",
}
URI = re.compile(r"[A-Za-z0-9._~:/?\[\]@!$&'()*+,;=%#-]+")
HOST = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")


def hosts(value):
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError("invalid host allowlist")
    items = value.split(",") if value else []
    if len(items) > 32 or any(not HOST.fullmatch(x) for x in items):
        raise ValueError("expected exact lowercase public DNS hostnames")
    return frozenset(items)


# Only inspect parameter names. Do not decode or reconstruct the resource,
# including public search terms or Dropbox's explicit shared link selector.
CREDENTIAL_FIELDS = frozenset({
    "access_token", "refresh_token", "id_token", "token", "key", "api_key",
    "apikey", "client_secret", "password", "passwd", "signature", "sig",
    "x_amz_signature", "x_amz_security_token", "x_goog_signature", "auth",
    "authorization", "code", "private_token", "oauth_token", "api_token",
})


def credential_url(value):
    try:
        url = urlsplit(value)
        if url.username is not None or url.password is not None:
            return True
        for field in re.split(r"[&;]", url.query):
            name, sep, _ = field.partition("=")
            if sep and unquote_plus(name).strip().lower().replace("-", "_") in CREDENTIAL_FIELDS:
                return True
    except ValueError:
        return True
    return False


def checked_url(value, allowed):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or not URI.fullmatch(value) or re.search(r"%(?![0-9a-fA-F]{2})",value):
        raise ValueError("invalid URL")
    u = urlsplit(value)
    if (u.scheme not in ("http", "https") or not u.hostname or not HOST.fullmatch(u.hostname)
            or u.hostname not in allowed or credential_url(value)
            or u.port not in (None, 443 if u.scheme == "https" else 80)
            or u.netloc.lower() not in (u.hostname, u.hostname+(":443" if u.scheme == "https" else ":80"))):
        raise ValueError("URL not allowed")
    return urlunsplit((u.scheme, u.hostname, u.path or "/", u.query, ""))


def resolve_public(host, port):
    # IPv4 public unicast only in this preview. Reject any mixed private answer.
    answers = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)
    if not answers or len(answers) > 64:
        raise ValueError("DNS response limit")
    addresses = []
    for family, kind, proto, _, addr in answers:
        ip = ipaddress.IPv4Address(addr[0])
        if family != socket.AF_INET or not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise ValueError("nonpublic address")
        addresses.append(str(ip))
    return addresses[0]


def pinned_connection(url):
    u = urlsplit(url)
    port = 443 if u.scheme == "https" else 80
    ip = resolve_public(u.hostname, port)
    if u.scheme == "https":
        # Verify certificate and SNI against the original allowlisted host.
        conn = http.client.HTTPSConnection(u.hostname, port, timeout=4, context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(u.hostname, port, timeout=4)
    def connect_pinned(_address, timeout, source_address=None):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.settimeout(timeout)
            sock.connect((ip, port))
            return sock
        except BaseException:
            sock.close()
            raise
    conn._create_connection = connect_pinned
    return conn


class PlainHTML(HTMLParser):
    SKIP = {"title", "script", "style", "template", "noscript", "svg", "iframe", "object", "head"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre", "td", "th"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.parts = []
        self.size = 0

    def add(self, data):
        self.size += len(data.encode("utf-8"))
        if self.size > MAX_SOURCE:
            raise ValueError("extracted text limit")
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        # HTML permits an omitted </head> before body content.
        if self.hidden == ["head"] and tag not in {
                "base", "link", "meta", "title", "noscript", "script", "style", "template", "head"}:
            self.hidden.pop()
        if tag in self.SKIP:
            if len(self.hidden) >= 64:
                raise ValueError("HTML nesting limit")
            self.hidden.append(tag)
        elif not self.hidden and tag in self.BLOCK:
            self.add("\n")

    def handle_startendtag(self, tag, attrs):
        if not self.hidden and tag in self.BLOCK:
            self.add("\n")

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        elif not self.hidden and tag in self.BLOCK:
            self.add("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.add(data)

    def result(self):
        return "\n".join(line for x in "".join(self.parts).splitlines() if (line := " ".join(x.split()))).encode("utf-8")


def extract(raw, content_type, charset):
    if charset is not None and charset.lower() not in ("utf-8", "utf8", "us-ascii"):
        raise ValueError("unsupported web character encoding")
    text = raw.decode("ascii" if charset and charset.lower() == "us-ascii" else "utf-8", errors="strict")
    if "\x00" in text:
        raise ValueError("NUL in response")
    if content_type == "text/html":
        parser = PlainHTML()
        parser.feed(text)
        parser.close()
        result = parser.result()
    elif content_type == "text/plain":
        result = raw
    else:
        raise ValueError("unsupported media type")
    decode(result)
    return result


class ProviderFailure(ValueError):
    """Only these public categories may reach the caller."""
    def __init__(self,reason):
        if reason not in ("challenge","rate","denied","temporary","provider","internal","timeout"):
            raise ValueError("invalid provider error")
        self.reason=reason
        super().__init__("web response status")


class PageText(bytes):
    """Keep the original response body bound to the exact extraction."""


def document_text(raw, media):
    import subprocess
    import xml.etree.ElementTree as ET
    import zipfile
    import zlib
    from knowledge_import import extract_pdf, extract_zip
    try:
        kind = DOCUMENT_MEDIA[media]
        result = extract_pdf(raw) if kind == "pdf" else extract_zip(raw, kind)
        decode(result)
        return result
    except (zipfile.BadZipFile, ET.ParseError, subprocess.SubprocessError, zlib.error,
            LookupError, RuntimeError, OverflowError, FileNotFoundError) as exc:
        raise ValueError("web document unreadable or parser missing") from exc


def fetch_page(value, allowed, *, search_media=None, brave_token=None, documents=False):
    # A configured query endpoint must answer directly. Never forward a
    # search query on redirect or enable JSON for ordinary knowledge imports.
    if search_media not in (None, "application/json", "text/html"):
        raise ValueError("invalid search type")
    if documents and (search_media or brave_token is not None):
        raise ValueError("documents only allowed on explicit import")
    accepted = ("text/html", "text/plain")
    if documents:
        # Managed imports must always use the reviewed workbook flow.
        accepted += tuple(media for media, kind in DOCUMENT_MEDIA.items()
                          if kind not in ("xlsx","ods") or documents=="operator")
    url = checked_url(value, allowed)
    headers={"Accept":search_media or ", ".join(accepted), "Accept-Encoding":"identity",
             "User-Agent":"StratoTensor-Knowledge/0.1 (https://github.com/desalvo/stratotensor)",
             "Connection":"close"}
    if brave_token is not None:
        # Never attach credentials to a result, redirect or configurable endpoint.
        if (search_media!="application/json" or not url.startswith("https://api.search.brave.com/res/v1/web/search?")
                or not re.fullmatch(r"[A-Za-z0-9._~-]{12,256}",brave_token)):
            raise ValueError("invalid credential destination")
        headers["X-Subscription-Token"]=brave_token
    for hop in range(MAX_REDIRECTS + 1):
        conn = pinned_connection(url)
        try:
            u = urlsplit(url)
            target = u.path + ("?" + u.query if u.query else "")
            conn.request("GET",target,headers=headers)
            with conn.getresponse() as r:
                if r.status in (301, 302, 303, 307, 308):
                    locations = r.headers.get_all("Location", [])
                    if search_media or hop == MAX_REDIRECTS or len(locations) != 1:
                        raise ValueError("redirect rejected")
                    # Reject raw controls before urljoin can normalize them.
                    if not URI.fullmatch(locations[0]):
                        raise ValueError("redirect invalid")
                    nxt = checked_url(urljoin(url, locations[0]), allowed)
                    if u.scheme == "https" and urlsplit(nxt).scheme != "https":
                        raise ValueError("HTTPS downgrade rejected")
                    url = nxt
                    continue
                if r.status != 200:
                    if search_media:
                        reason={202:"challenge",401:"denied",403:"denied",429:"rate",408:"timeout"}.get(
                            r.status,"temporary" if 500<=r.status<600 else "provider")
                        raise ProviderFailure(reason)
                    raise ValueError("web response status")
                types = r.headers.get_all("Content-Type", [])
                enc = r.headers.get_all("Content-Encoding", [])
                te = r.headers.get_all("Transfer-Encoding", [])
                lengths = r.headers.get_all("Content-Length", [])
                if (len(types) != 1 or (enc and [v.lower() for v in enc] != ["identity"])
                        or (te and [v.lower() for v in te] != ["chunked"]) or (te and lengths)
                        or len(lengths) > 1 or (lengths and (not re.fullmatch(r"[0-9]{1,8}", lengths[0]) or int(lengths[0]) > MAX_WIRE))):
                    raise ValueError("response headers rejected")
                media = types[0].split(";",1)[0].strip().lower()
                if media not in ((search_media,) if search_media else accepted):
                    raise ValueError("unsupported media type")
                raw = r.read(MAX_WIRE+1)
                if not raw or len(raw)>MAX_WIRE or (lengths and len(raw)!=int(lengths[0])):
                    raise ValueError("web response size")
                if search_media:
                    return raw, hashlib.sha256(raw).hexdigest(), url
                text = PageText(document_text(raw, media) if media in DOCUMENT_MEDIA else
                                extract(raw, media, r.headers.get_content_charset()))
                text.original = raw
                return text, hashlib.sha256(raw).hexdigest(), url
        finally:
            conn.close()
    raise ValueError("redirect limit")


def _timeout(_signum, _frame):
    raise TimeoutError("web import deadline")


def refresh_web(store, source_id, allowed, revision=None, *, operator=False):
    # Read the stored final URL, then close SQLite before any network I/O.
    with KnowledgeIndex(store) as index:
        label, url, current = index.web_source(source_id, revision)
    return import_web(store, source_id, label, url, allowed, expected_revision=current, operator=operator)


def import_web(store, source_id, label, url, allowed, *, expected_revision=None, operator=False):
    source_id, label = checked_id(source_id), checked_name(label)
    raw, digest, final = download_page(url, allowed, operator=operator)
    with KnowledgeIndex(store) as index:
        return index.ingest(source_id, label, raw, source_format="web", original_sha256=digest,
                            source_url=final, expected_revision=expected_revision, original=getattr(raw,"original",None))


def download_page(url, allowed, *, operator=False):
    # Both CLI and fixed RPC run in a dedicated POSIX main-thread process.
    old = signal.signal(signal.SIGALRM, _timeout)
    signal.alarm(12)
    try:
        try:
            raw, digest, final = fetch_page(url, allowed, documents="operator" if operator else True)
        except http.client.HTTPException as exc:
            raise ValueError("web protocol rejected") from exc
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
    return raw, digest, final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", required=True)
    parser.add_argument("--allow-hosts", required=True)
    parser.add_argument("id")
    parser.add_argument("--refresh", action="store_true", help="refresh the stored web source by ID")
    parser.add_argument("label", nargs="?")
    parser.add_argument("url", nargs="?")
    args = parser.parse_args()
    if (args.refresh and args.label is not None) or (not args.refresh and args.url is None):
        parser.error("use ID LABEL URL or --refresh ID")
    try:
        from knowledge_index import require_operator_plugin
        require_operator_plugin()
        allowed = hosts(args.allow_hosts)
        result = (refresh_web(args.store, args.id, allowed, operator=True) if args.refresh else
                  import_web(args.store, args.id, args.label, args.url, allowed, operator=True))
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (ValueError, OSError, sqlite3.Error):
        print("Web knowledge import rejected or unavailable.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
