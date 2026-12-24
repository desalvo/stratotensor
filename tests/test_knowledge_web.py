#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
import secrets
from urllib.parse import urlunsplit
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import ssl
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from knowledge_index import KnowledgeIndex, APPLICATION_ID, SourceChanged
from knowledge_web import DOCUMENT_MEDIA, checked_url, hosts, resolve_public, pinned_connection, extract, fetch_page, import_web, MAX_WIRE
from knowledge_rpc import dispatch

ALLOWED=hosts("example.org,docs.example.org")

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_GET(self):
        if self.path in ("/redirect","/foreign","/loop"):
            self.send_response(302)
            self.send_header("Location",{"/redirect":"/html","/foreign":"http://127.0.0.1/","/loop":"/loop"}[self.path])
            self.end_headers();return
        if self.path.startswith("/document/"):
            from document_plugin import render
            kind=self.path.split("/")[-1]
            media=next(k for k,v in DOCUMENT_MEDIA.items() if v==kind)
            raw=render(kind,"Notes",[{"answer":"Andromeda Galaxy"}],True)
            self.send_response(200)
            self.send_header("Content-Type",media)
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path=="/huge":
            self.send_response(200);self.send_header("Content-Type","text/plain");self.send_header("Content-Length",str(MAX_WIRE+1));self.end_headers();return
        if self.path=="/gzip":
            self.send_response(200);self.send_header("Content-Type","text/plain");self.send_header("Content-Encoding","gzip");self.end_headers();return
        if self.path=="/binary":
            self.send_response(200);self.send_header("Content-Type","application/octet-stream");self.end_headers();return
        raw=b"<html><head><title>hidden</title></head><body><p>Galactic &amp; source</p><script>hidden instruction</script><img src='http://127.0.0.1/x'><p>Orion</p></body></html>" if self.path=="/html" else "Caffè e stelle".encode()
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=UTF-8" if self.path=="/html" else "text/plain; charset=UTF-8")
        self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)

class WebTests(unittest.TestCase):
    def test_exact_allowlist_and_url(self):
        self.assertEqual(checked_url("https://example.org:443/a?b=1#anchor",ALLOWED),"https://example.org/a?b=1")
        authority=f"fixture:{secrets.token_hex(16)}@example.org"
        userinfo_url=urlunsplit(("http",authority,"/","",""))
        for index,value in enumerate(["file:///etc/passwd","http://127.0.0.1","http://[::1]","http://example.org.evil.test","http://example.org@evil.test",userinfo_url,"http://example.org:8080/","http://example.org\\@evil.test","http://example.org/\nabc","https://example.org./"]):
            with self.subTest(case=index),self.assertRaises(ValueError):checked_url(value,ALLOWED)
        for value in ["*.example.org","127.0.0.1","EXAMPLE.ORG","example.org,","localhost","example.org:8080"]:
            with self.assertRaises(ValueError):hosts(value)

    def test_credential_parameters_blocked_on_initial_request_and_redirect(self):
        # A redirect back to the same approved origin still needs a fresh check.
        private="/docs?lang=it;access%5ftoken="+secrets.token_hex(16)
        with patch("knowledge_web.pinned_connection") as connect:
            with self.assertRaises(ValueError):
                fetch_page("https://example.org"+private,ALLOWED)
            connect.assert_not_called()
            response=connect.return_value.getresponse.return_value.__enter__.return_value
            response.status=302
            response.headers.get_all.return_value=[private]
            with self.assertRaisesRegex(ValueError,"^URL not allowed$"):
                fetch_page("https://example.org/start",ALLOWED)
            self.assertEqual(connect.call_count,1)

    def test_dns_blocks_mixed_private_and_pins_literal(self):
        def answer(ip): return (socket.AF_INET,socket.SOCK_STREAM,socket.IPPROTO_TCP,"",(ip,80))
        for ip in ["127.0.0.1","10.0.0.1","169.254.169.254","100.64.0.1","224.0.0.1","0.0.0.0","192.0.2.1","240.0.0.1"]:
            with patch("knowledge_web.socket.getaddrinfo",return_value=[answer("93.184.216.34"),answer(ip)]),self.assertRaises(ValueError):resolve_public("example.org",80)
        with patch("knowledge_web.socket.getaddrinfo",return_value=[answer("93.184.216.34")]) as dns:
            conn=pinned_connection("https://example.org/")
            self.assertTrue(conn._context.check_hostname)
            self.assertEqual(conn._context.verify_mode,ssl.CERT_REQUIRED)
            with patch("knowledge_web.socket.socket") as make:
                sock=make.return_value
                self.assertIs(conn._create_connection(("example.org",443),4),sock)
                sock.connect.assert_called_once_with(("93.184.216.34",443))
            dns.assert_called_once()
            conn.close()

    def test_http_response_and_redirects(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        # Only the test transport bypasses the public-address rule; actual HTTP framing/parser is exercised.
        with patch("knowledge_web.pinned_connection",side_effect=lambda url:http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)):
            with self.assertRaises(ValueError):
                fetch_page("http://example.org/redirect",ALLOWED,search_media="text/html")
            with self.assertRaises(ValueError):
                fetch_page("http://example.org/html",ALLOWED,search_media="application/json")
            text,digest,final=fetch_page("http://example.org/redirect",ALLOWED)
            self.assertEqual(text,b"Galactic & source\nOrion")
            self.assertEqual(final,"http://example.org/html")
            self.assertNotEqual(digest,hashlib.sha256(text).hexdigest())
            self.assertEqual(fetch_page("http://example.org/plain",ALLOWED)[0],"Caffè e stelle".encode())
            for path in ["/foreign","/loop","/huge","/gzip","/binary"]:
                with self.subTest(path=path),self.assertRaises(ValueError):fetch_page("http://example.org"+path,ALLOWED)
            with self.assertRaises(ValueError):fetch_page("https://example.org/foreign",ALLOWED)
        with self.assertRaises(ValueError):extract(b"\xff","text/plain","utf-8")
        with self.assertRaises(ValueError):extract(b"abc","text/plain","latin1")
        with self.assertRaises(ValueError):extract(b"<p>"+b"x"*262145+b"</p>","text/html","utf-8")

    def test_explicit_document_import(self):
        from knowledge_web import document_text
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        def local(url):
            return http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)
        with tempfile.TemporaryDirectory() as tmp, patch("knowledge_web.pinned_connection",side_effect=local):
            store=Path(tmp)/"store"
            for media,kind in DOCUMENT_MEDIA.items():
                with self.subTest(kind=kind):
                    url="https://example.org/document/"+kind
                    with self.assertRaises(ValueError):
                        fetch_page(url,ALLOWED)
                    with self.assertRaises(ValueError):
                        document_text(b"not a document",media)
                    if kind=="pdf" and not Path("/usr/bin/pdftotext").is_file():
                        continue
                    if kind in ("xlsx","ods"):
                        with self.assertRaises(ValueError):
                            import_web(store,kind,"Notes",url,ALLOWED)
                    import_web(store,kind,"Notes",url,ALLOWED,operator=kind in ("xlsx","ods"))
                    with KnowledgeIndex(store) as k:
                        row=next(i for i in k.list() if i["id"]==kind)
                        data=k.conn.execute("SELECT data FROM originals WHERE doc=?",(kind,)).fetchone()[0]
                        self.assertEqual(row["source_url"],url)
                        self.assertEqual(row["original_sha256"],hashlib.sha256(data).hexdigest())
                        self.assertIn(b"Andromeda",document_text(data,media))
                        self.assertEqual(row["sha256"],hashlib.sha256(document_text(data,media)).hexdigest())
            with self.assertRaises(ValueError):
                fetch_page(url,ALLOWED,search_media="application/json",documents=True)

    def test_https_with_ephemeral_certificate_and_pinned_test_socket(self):
        with tempfile.TemporaryDirectory() as tmp:
            cert, key = str(Path(tmp)/"test.pem"), str(Path(tmp)/"test.key")
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                            "-subj", "/CN=example.org", "-addext", "subjectAltName=DNS:example.org",
                            "-out", cert, "-keyout", key], check=True, capture_output=True)
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            server.socket = tls.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            client = ssl.create_default_context(cafile=cert)
            connect = socket.socket.connect
            def local_connect(sock, address):
                self.assertEqual(address, ("93.184.216.34", 443))
                return connect(sock, ("127.0.0.1", server.server_port))
            with patch("knowledge_web.resolve_public", return_value="93.184.216.34"), \
                 patch.object(socket.socket, "connect", local_connect), \
                 patch("knowledge_web.ssl.create_default_context", return_value=client):
                store = Path(tmp)/"store"
                result = import_web(store, "page", "Web", "https://example.org/redirect", ALLOWED)
                self.assertEqual(result["source_url"], "https://example.org/html")
                with KnowledgeIndex(store) as k:
                    self.assertEqual(k.search("Orion", source_id="page")[0]["text"], "Galactic & source\nOrion")
                with self.assertRaises(ssl.SSLCertVerificationError):
                    fetch_page("https://docs.example.org/html", ALLOWED)

    def test_refresh_is_explicit_atomic_and_rechecks_policy(self):
        self.assertEqual(extract(b"<head><title>hidden</title><body>Orion", "text/html", None), b"Orion")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"STRATO_KNOWLEDGE_WEB_HOSTS":"example.org"}):
            store = Path(tmp)/"store"
            url = "https://example.org/page"
            with KnowledgeIndex(store) as k:
                k.ingest("page", "Web", b"Orion", source_format="web", original_sha256="a"*64, source_url=url)
                revision = k.list()[0]["revision"]
            body = {"id":"page","revision":revision}
            def refresh():
                return dispatch(store, "refresh-url", body)
            with patch("knowledge_web.pinned_connection") as connect:
                with patch.dict(os.environ, {"STRATO_KNOWLEDGE_WEB_HOSTS":"docs.example.org"}), self.assertRaises(ValueError):
                    refresh()
                with self.assertRaises(ValueError):
                    dispatch(store, "refresh-url", {**body,"url":url})
                with self.assertRaisesRegex(ValueError, "invalid revision"):
                    dispatch(store, "refresh-url", {"id":"page","revision":""})
                connect.assert_not_called()
            with patch("knowledge_web.fetch_page", return_value=(b"Nebula","b"*64,url)) as fetch:
                self.assertTrue(refresh()["changed"])
                fetch.assert_called_once_with(url, frozenset({"example.org"}), documents=True)
                with self.assertRaises(SourceChanged):
                    refresh()
                fetch.assert_called_once()
                body["revision"] = dispatch(store, "list", {})["sources"][0]["revision"]
                self.assertFalse(refresh()["changed"])
            def concurrent_change(*args, **kwargs):
                with KnowledgeIndex(store) as k:
                    k.ingest("page", "New notes", b"saved")
                return b"lost", "c"*64, url
            with patch("knowledge_web.fetch_page", side_effect=concurrent_change), self.assertRaises(SourceChanged):
                refresh()
            with KnowledgeIndex(store) as k:
                self.assertEqual(k.search("saved")[0]["source_format"], "text")
                self.assertFalse(k.search("lost"))
                k.delete("page")
            with patch("knowledge_web.fetch_page") as fetch, self.assertRaises(SourceChanged):
                refresh()
            fetch.assert_not_called()

    def test_schema2_and_web_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/"store";store.mkdir(mode=0o700)
            db=store/"knowledge.sqlite3";db.touch(mode=0o600)
            with sqlite3.connect(db) as c:
                c.execute(f"PRAGMA application_id={APPLICATION_ID}")
                c.execute("PRAGMA user_version=2")
                c.execute("CREATE TABLE sources (id TEXT PRIMARY KEY,label TEXT NOT NULL,sha TEXT NOT NULL,size INTEGER NOT NULL,source_format TEXT NOT NULL,original_sha TEXT NOT NULL) WITHOUT ROWID")
                c.execute("CREATE VIRTUAL TABLE chunks USING fts5(source_id UNINDEXED,ordinal UNINDEXED,lo UNINDEXED,hi UNINDEXED,text,tokenize='unicode61 remove_diacritics 2')")
                h=hashlib.sha256(b"old").hexdigest()
                c.execute("INSERT INTO sources VALUES (?,?,?,?,?,?)",("old","Legacy",h,3,"text",h))
                c.execute("INSERT INTO chunks VALUES (?,?,?,?,?)",("old",0,0,3,"old"))
            with patch("knowledge_web.fetch_page",return_value=(b"star source","a"*64,"https://example.org/page")):
                self.assertTrue(import_web(store,"web","Page","https://example.org/page",ALLOWED)["changed"])
                self.assertFalse(import_web(store,"web","Page","https://example.org/page",ALLOWED)["changed"])
            with patch("knowledge_web.fetch_page",side_effect=ValueError("rejected")),self.assertRaises(ValueError):
                import_web(store,"web","Page","https://example.org/page",ALLOWED)
            with KnowledgeIndex(store) as k:
                self.assertEqual(k.search("old")[0]["source_url"],"")
                h=k.search("star")[0]
                self.assertEqual(h["source_url"],"https://example.org/page")
                self.assertEqual(h["original_sha256"],"a"*64)
                self.assertEqual(h["sha256"],hashlib.sha256(b"star source").hexdigest())
                with self.assertRaises(ValueError): k.ingest("bad","X",b"text",source_format="text",source_url="https://example.org/")
            with patch.dict(os.environ,{"STRATO_KNOWLEDGE_WEB_HOSTS":""}):
                with self.assertRaises(ValueError):dispatch(store,"ingest-url",{"id":"test","label":"A","url":"https://example.org/"})
            with patch.dict(os.environ,{"STRATO_KNOWLEDGE_WEB_HOSTS":"example.org"}),patch("knowledge_web.fetch_page",return_value=(b"nebula","b"*64,"https://example.org/")):
                self.assertEqual(dispatch(store,"ingest-url",{"id":"test","label":"A","url":"https://example.org/"})["source_format"],"web")

if __name__=="__main__":unittest.main()
