#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import sqlite3
import ssl
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from knowledge_index import KnowledgeIndex, APPLICATION_ID
from knowledge_web import checked_url, hosts, resolve_public, pinned_connection, extract, fetch_page, import_web, MAX_WIRE
from knowledge_rpc import dispatch

ALLOWED=hosts("example.org,docs.example.org")

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_GET(self):
        if self.path in ("/redirect","/foreign","/loop"):
            self.send_response(302)
            self.send_header("Location",{"/redirect":"/html","/foreign":"http://127.0.0.1/","/loop":"/loop"}[self.path])
            self.end_headers();return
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
        for value in ["file:///etc/passwd","http://127.0.0.1","http://[::1]","http://example.org.evil.test","http://example.org@evil.test","http://u:p@example.org/","http://example.org:8080/","http://example.org\\@evil.test","http://example.org/\nabc","https://example.org./"]:
            with self.subTest(value=value),self.assertRaises(ValueError):checked_url(value,ALLOWED)
        for value in ["*.example.org","127.0.0.1","EXAMPLE.ORG","example.org,","localhost","example.org:8080"]:
            with self.assertRaises(ValueError):hosts(value)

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
