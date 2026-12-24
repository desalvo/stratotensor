# SPDX-License-Identifier: EUPL-1.2
"""Offline verification inside an isolated EL10 image, with no external network."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from types import SimpleNamespace
from urllib.parse import urlsplit

sys.path.insert(0,"/src/tools")
import internal_search

assert os.geteuid()!=0 and internal_search.installed()
root=internal_search.WORKER.parent
sys.path.insert(0,str(root))
import worker

with tempfile.TemporaryDirectory() as d:
    os.environ.update(HOME=d, XDG_CACHE_HOME=d, TMPDIR=d)
    os.chdir(d)
    worker.start()
    from searx.search import PROCESSORS
    for name in worker.ENGINES:
        proc=PROCESSORS[name]
        link="https://example.org/"+name
        # Exercise the actual SearXNG request builder, dispatcher, scoring
        # and result projection. Only the provider transport and parser are fixtures.
        with patch.object(proc,"_send_http_request",return_value=SimpleNamespace()) as send, \
             patch.object(proc.engine,"response",return_value=[dict(title="fixture",url=link,content="example")]):
            reply=worker.lookup({"terms":"public fixture","engine":name})
            assert send.call_count==1
            url=urlsplit(send.call_args.args[0]["url"])
            assert url.scheme=="https" and name in url.hostname.split(".")
            assert reply=={"results":[{"engine":name,"url":link}]},reply
    import subprocess
    launch=subprocess.Popen
    def diagnostic(*args,**kwargs):
        kwargs["stderr"]=None
        return launch(*args,**kwargs)
    with patch.object(subprocess,"Popen",diagnostic):
        assert internal_search.invoke({"action":"check"})=={"ready":True,"engines":["google","bing"]}
    assert internal_search.status()=={"installed":True,"ready":True}
    try:
        internal_search.invoke({"engine":"other","terms":"fixture"})
    except ValueError:
        pass
    else:
        raise AssertionError("unexpected provider accepted")
print("Verified isolated SearXNG readiness, Google and Bing dispatch and refusal of unknown engines")
