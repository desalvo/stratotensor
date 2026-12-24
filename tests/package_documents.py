# SPDX-License-Identifier: EUPL-1.2
"""Verify twelve exports on a temporary managed service using extracted package files."""
from pathlib import Path
import hashlib
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time

from native_server_smoke import native_process,port,gguf_fixture
if len(sys.argv)!=2 or not Path(sys.argv[1]).is_absolute():
    raise SystemExit("Pass the absolute path to the staged usr directory")
binary=Path(sys.argv[1])
app=binary/'share/stratotensor'
sys.path.insert(0,str(app/'tools'))
from knowledge_import import extract_zip,extract_pdf
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    model = d / "tiny.gguf"
    gguf_fixture(model, quantized=True, chat=True)
    secret = secrets.token_hex(32)
    password = secrets.token_urlsafe(21)
    with native_process(binary/"bin/strato-native-server", binary/"libexec/stratotensor",
                        binary/"bin/strato-decode", model, hashlib.sha256(model.read_bytes()).hexdigest(),
                        64, secret) as p:
        cp=port()
        env = dict(PATH=os.environ["PATH"], STRATO_GRAVATAR="0", STRATO_PORT=str(cp),
                   STRATO_ACCOUNTS="1", STRATO_STUDIO="1", STRATO_INFERENCE="1",
                   STRATO_REFERENCE_PORT=str(p), STRATO_REFERENCE_TOKEN=secret,
                   STRATO_KNOWLEDGE_STORE=str(d/'db'))

        def cli(*args,data=None,fail=None):
            raw=(password+'\n' if 'bootstrap' in args else json.dumps(data) if data else '').encode()
            proc=subprocess.run(['node','apps/control/cli.mjs',*args],cwd=app,env=env,input=raw,capture_output=True,timeout=25)
            if fail:
                assert proc.returncode and fail in proc.stderr.decode(),args
                return
            assert not proc.returncode, (args,proc.stderr.decode()[:250])
            if 'bootstrap' not in args:
                return json.loads(proc.stdout.decode().splitlines()[-1])

        corpus=d/'terms'
        corpus.write_text("oak wooded forest\nelm wooded forest\noak leaf trunk\nelm leaf trunk\n"
                          "cloud hail rain\nsnow hail rain\ncloud storm cold\nsnow storm cold\n")
        model_file=d/'domain.vec'
        receipt=cli('rag','fit',corpus,model_file)
        assert cli('rag','check',model_file)==receipt
        env.update(STRATO_RAG_VECTORS=str(model_file),STRATO_RAG_SHA256=receipt['sha256'])
        cli('account','bootstrap')
        control=subprocess.Popen(['node','apps/control/server.mjs'],cwd=app,env=env,stdout=subprocess.DEVNULL)
        try:
            for _ in range(120):
                try:
                    if cli('server','status')['accountsConfigured']:break
                except AssertionError:
                    if control.poll() is not None:raise
                time.sleep(.1)
            else:raise RuntimeError('No control server')
            env['STRATO_SESSION']=cli('account','login',data=dict(name='admin',password=password))['token']
            assert not cli('plugin','list')['documents']
            state=cli('plugin','enable','documents')
            assert state['documents'] and not state['knowledge']
            cli('knowledge','list',fail='403')
            first=cli('server','generate',data=dict(prompt="A",max_new_tokens=3))['file']
            chat=env['STRATO_CHAT']=first['chat']
            second=cli('server','stream',data=dict(prompt="A",max_new_tokens=3))['file']
            assert second['chat']==chat and second['turn']>first['turn']
            print('PASS native generate + stream, documents enabled, Knowledge closed',flush=True)
            hashes={}
            poppler=Path("/usr/bin/pdftotext").is_file()
            for fmt in ['pdf','docx','odt','pptx','odp','xlsx','ods','txt','md','html','json','csv']:
                obj=cli('sandbox','export',data=dict(id=chat,title='Analisi qualità',format=fmt))
                out=d/obj['name']
                cli('sandbox','download',obj['id'],out)
                data=out.read_bytes()
                assert hashlib.sha256(data).hexdigest()==obj['sha']
                hashes[obj['id']]=obj['sha']
                if fmt in ('txt','md','html','json','csv'):
                    assert data.decode().count('AAA')==2
                    if fmt=='json':
                        assert [m['role'] for m in json.loads(data)['messages']]==['user','assistant']*2
                elif fmt!='pdf' or poppler:
                    text=extract_pdf(data) if fmt=='pdf' else extract_zip(data,fmt)
                    assert text.count(b'AAA')==2,(fmt,text[:600])
                else:
                    assert data.startswith(b'%PDF-')
                saved=cli('library','save',data=dict(id=obj['id']))
                if fmt=='pdf' and not poppler:
                    cli('library','context',data=dict(id=saved['id']),fail='424')
                else:
                    assert 'AAA' in cli('library','context',data=dict(id=saved['id']))['text']
                print('PASS export, download digest, Library handling',fmt,flush=True)
            link=cli('sandbox','share-chat',data=dict(id=chat,access='public',hours=1))
            cli('sandbox','redeem',data=dict(secret=link['secret'],id=obj['id']),fail='404')
            cli('plugin','disable','documents')
            cli('sandbox','export',data=dict(id=chat,title='No',format='pdf'),fail='403')
            cli('recovery','keygen',d/'key')
            for a in [cli('recovery','backup',d/'key',d/'arc'),cli('recovery','restore',d/'key',d/'arc',d/'restore')]:
                assert [a[k] for k in ['chats','turns','sandbox_files','library_files','document_exports']]==[1,2,14,12,12]
            with sqlite3.connect(d/'restore'/'knowledge.sqlite3') as db:
                assert {i:hashlib.sha256(data).hexdigest() for i,data in db.execute('SELECT id,data FROM outputs JOIN document_exports ON id=file')}==hashes
                assert not db.execute("SELECT COUNT(*) FROM chat_links").fetchone()[0]
            print("PASS 12 exports, restored identical bytes in sandbox, 12 saved files, no sharing links")
            cli('plugin','enable','rag')
            cli('knowledge','ingest',data=dict(id="trees",label="Research",text="elm"))
            def search(mode,query="oak",fail=None):
                return cli("knowledge","rag-search",data=dict(mode=mode,query=query),fail=fail)
            assert not search("semantic")["hits"]
            cli('knowledge','activate',data=dict(ids=["trees"]))
            env.update(STRATO_MCP="1",STRATO_MCP_TOKEN=env["STRATO_SESSION"])
            endpoint=f"http://127.0.0.1:{cp}/mcp"
            assert "strato_search_text" in cli("mcp","stdio","list")["tools"]
            cli("mcp","http","list",endpoint,fail="MCP operation failed")
            cli("plugin","enable","mcp")
            quotes=cli("mcp","http","strato_quote_knowledge",endpoint,data=dict(queries=["elm","oak"]))
            cli("plugin","disable","mcp")
            cli("mcp","http","list",endpoint,fail="MCP operation failed")
            batch=cli("knowledge","rag-quotes",data=dict(queries=["elm","oak"]))
            assert batch==quotes
            assert batch["generated_tokens"]==0 and batch["results"][0]["text"]=="elm"
            assert batch["results"][1]=={"status":"missing"}
            assert not search("keyword")["hits"]
            for mode in ("hybrid","semantic"):
                result=search(mode)
                assert result["encoder"]==receipt["sha256"]
                assert result["hits"][0]["text"]=="elm"
            model_file.write_bytes(b"changed")
            search("hybrid",fail="424")
            assert search("keyword","elm")["hits"]
            cli('plugin','disable','rag')
            search("semantic",fail="403")
            print("PASS offline fit, pinned vector retrieval, digest change and plugin disable")
        finally:
            control.terminate()
            control.wait(timeout=10)
