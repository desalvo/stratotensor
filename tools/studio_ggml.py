# SPDX-License-Identifier: EUPL-1.2
"""Direct llama/ggml resident worker with bounded pipes and no network listener."""
from pathlib import Path
import math
import os
import re
import subprocess
import tempfile
import time

import device_memory
from chat_messages import pack_messages
from reference_service import BadRequest, HipBenchmarkError, AcceleratorPipe, snapshot_model
from studio_bundled import WEIGHTS, hip_device, hip_environment
from qwen_download import LARGE, QWEN_MOE, verified_path, installed_bytes


# Only this shape has replicated, matched direct and checkpoint-free stock
# timings on the full Qwen4 workload. Never generalise to another quantization.
PAIRED_MOE = "Qwen4-35B-A3B-Q4_K_M"
PAIRED_TARGET = ("hip", "gfx1151", 0)


def paired_profile(name, target, threads):
    return (name == PAIRED_MOE and tuple(target[:3]) == PAIRED_TARGET and threads == 8
            and os.environ.get("STRATO_GGML_TILE", "512") == "512"
            and os.environ.get("STRATO_GGML_VECTOR", "0") == "0"
            and os.environ.get("STRATO_GGML_GREEDY", "1") == "1")


def snapshot_budget():
    """Use current host/cgroup headroom after loading the resident MoE."""
    room = device_memory.available()
    if type(room) is not int or room <= 0:
        return 0
    reserve = device_memory.worker_policy(moe=True)["reserveMiB"] * device_memory.MIB
    return min(128 * device_memory.MIB, max(0, room - reserve))


def snapshot_receipt(row, proposed, replay, restored, saved, elapsed, limit=64*1024**2):
    if (type(limit) is not int or not 0 <= limit <= 128*1024**2 or
            type(row.get("snapshotLimitBytes",limit)) is not int or row.get("snapshotLimitBytes",limit)!=limit):
        raise ValueError("invalid checkpoint budget")
    required, written = row["requiredBytes"], row["writtenBytes"]
    action, recovery, seconds = row["saveStatus"], row["restoreStatus"], row["restoreSeconds"]
    if (any(type(n) is not int or not 0 <= n < 2**64 for n in (required, written))
            or type(seconds) not in (int,float) or not 0 <= seconds <= elapsed):
        raise ValueError("invalid checkpoint size or time")
    expected = ("not-attempted" if not proposed else "zero-size" if not required else
                "over-limit" if required > limit else "saved" if written == required else
                "allocation-failed" if action=="allocation-failed" and not written else "short-write")
    reasons = (("not-needed",) if not replay else ("no-checkpoint",) if not saved else
               ("restored",) if restored else ("short-read","invalid-position","position-mismatch"))
    if (action != expected or recovery not in reasons or saved != (required if action == "saved" else 0)
            or written>required or not proposed and required or written and action not in ("saved","short-write")
            or seconds and (not saved or not replay)):
        raise ValueError("inconsistent checkpoint")
    return dict(snapshotLimitBytes=limit,requiredBytes=required,writtenBytes=written,saveStatus=action,
                restoreStatus=recovery,restoreMs=seconds*1000)


def prefix_receipt(row, arrived, last, size, checked, common, anchor):
    # A rebase describes the poll that actually diverged, not necessarily
    # the first one with stable tokens. Validate both observations separately.
    first, width, kept = (row[k] for k in ("firstAt","rebaseCompared","rebaseCommon"))
    if (any(type(n) is not int or n<0 for n in (first,width,kept))
            or bool(first)!=bool(checked)
            or first and not (0<arrived<=first<=last and checked<=first and checked<size)
            or not anchor and (width or kept)
            or anchor and not (0<first<=anchor and kept<width<=anchor and width<size)
            or anchor and first==anchor and (width,kept)!=(checked,common)
            or anchor and first<anchor and common!=checked):
        raise ValueError("invalid prefix evidence")
    return dict(firstAt=first,rebaseCompared=width,rebaseCommon=kept)


def alignment_receipt(row, arrived, budget, anchors):
    names = ("alignedAt","sourceAfter","anchorWidth","sourceTokens","missedAnchors")
    at, after, width, tokens, misses = (row[k] for k in names)
    if (any(type(row[k]) is not int or row[k]<0 for k in names)
            or bool(tokens)!=bool(arrived) or tokens>budget or misses>12
            or not arrived and misses or bool(at)!=bool(anchors)
            or not at and (after or width)
            or at and (at!=anchors[0][0] or not arrived<=at or not 1<=width<=min(at,after)
                       or not (at==after==width or 3<=width<=12)
                       or any(after+start-at+span>=tokens for start,span,_ in anchors))):
        raise ValueError("invalid alignment evidence")
    return {key:row[key] for key in names}


class Direct(AcceleratorPipe):
    def __init__(self, state, name, threads, *, target, binary, digest, payload, sampling=None, audit=None,
                 diagnostics=None, text_draft=False, field_timing=False, field_verify=False):
        if field_verify and (not field_timing or audit is not None or sampling is not None):
            raise BadRequest("invalid field verification profile")
        if field_timing and (text_draft or tuple(target[:3]) != PAIRED_TARGET or threads != 8
                             or name not in ("Qwen3-4B-Q4_K_M", PAIRED_MOE)):
            raise BadRequest("invalid field timing profile")
        self.field_timing = field_timing
        self.on_first = None
        self.name = name
        self.moe = name in QWEN_MOE
        self.routing = {}
        self.text_draft = text_draft
        self.draft_pipe = None
        if text_draft and (name not in ("Qwen3-4B-Q4_K_M", PAIRED_MOE) or threads != 8
                           or audit != (512,False)
                           or sampling != "graph" or tuple(target[:3]) != PAIRED_TARGET):
            raise BadRequest("invalid text draft profile")
        if self.moe and sampling == "lookahead":
            raise BadRequest("invalid ggml benchmark mode")
        api, _, ordinal = target[:3]
        self.backend = "stratotensor-ggml-" + api
        self.tmp = tempfile.TemporaryDirectory(prefix="studio-ggml-")
        self.process = None
        self.timings = {}
        folder = Path(self.tmp.name)
        try:
            if api == "hip":
                env = hip_environment(folder, ordinal)
            else:
                env = dict(PATH="/usr/bin:/bin", HOME=str(folder), LC_ALL="C.UTF-8",
                           CUDA_VISIBLE_DEVICES=str(ordinal), CUDA_DEVICE_ORDER="PCI_BUS_ID",
                           LD_LIBRARY_PATH="/usr/local/cuda-13.1/lib64:/usr/local/cuda/lib64")
            if field_timing:
                env["STRATO_GGML_FIELD_TIMING"] = "1"
            controlled = tuple(target[:3]) == PAIRED_TARGET and name in ("Qwen3-4B-Q4_K_M",PAIRED_MOE)
            self.canonical = controlled and sampling is None and audit is None and not text_draft
            if self.canonical:
                env["STRATO_GGML_CANONICAL"] = "1"
            self.audit = audit
            self.audit_ids = None
            env["STRATO_GGML_TEXT_DRAFT"] = str(int(text_draft))
            self.sampling = sampling
            mode = {"host":"0", "graph":"1", "verify":"verify", "lookahead":"1"}.get(sampling, os.environ.get("STRATO_GGML_GREEDY", "1"))
            if field_verify:
                mode = "verify"
            if mode not in ("0", "1", "verify"):
                mode = "0"
            env["STRATO_GGML_GREEDY"] = mode
            self.lookahead = not self.moe and (sampling == "lookahead" or
                              (sampling is None and mode != "0" and os.environ.get("STRATO_GGML_LOOKAHEAD") == "1"))
            env["STRATO_GGML_LOOKAHEAD"] = "1" if self.lookahead else "0"
            cache = None if self.moe else os.environ.get("STRATO_GGML_KV")
            self.kv = env["STRATO_GGML_KV"] = cache if cache in ("auto","q8_0") else "default"
            env["STRATO_GGML_WARMUP"] = "0" if os.environ.get("STRATO_GGML_WARMUP")=="0" else "1"
            tile = 1024 if os.environ.get("STRATO_GGML_TILE")=="1024" else 512
            vector = os.environ.get("STRATO_GGML_VECTOR")=="1"
            allow_append = False
            if audit is None and sampling is None and paired_profile(name, target, threads):
                # Match the measured math without exposing diagnostic token IDs.
                env["STRATO_GGML_F16_FLASH"] = "1"
                allow_append = (os.environ.get("STRATO_GGML_MOE_CONTINUE") == "1"
                                and os.environ.get("STRATO_GGML_PREFIX","0") == "1")
                if allow_append:
                    env["STRATO_GGML_MOE_CONTINUE"] = "1"
                    room = device_memory.available()
                    # This estimate precedes model load, unlike draft snapshots.
                    reserve = device_memory.worker_policy(state,moe=True)["reserveMiB"] * device_memory.MIB
                    left = max(0,(room or 0) - (payload or 0) - reserve - 1024*device_memory.MIB)
                    env["STRATO_GGML_CHECKPOINT_BYTES"] = str(min(128*device_memory.MIB,left))
            if audit is not None:
                # Isolated benchmark or confirmed draft chat. Never reuse KV.
                tile,vector = audit
                if tile not in (512,1024) or type(vector) is not bool or sampling not in ("graph","verify"):
                    raise ValueError("invalid ggml audit")
                self.kv = env["STRATO_GGML_KV"] = "default"
                env.update(STRATO_GGML_AUDIT="1",STRATO_GGML_WARMUP="0")
            env.update(STRATO_GGML_TILE=str(tile),STRATO_GGML_VECTOR=str(int(vector)))
            self.selection = {"0":"host", "1":"graph", "verify":"verify"}[mode]
            device = hip_device(folder, env, api=api, payload=payload, state=state, arch=target[1],
                                moe=self.moe, binary=binary, diagnostics=diagnostics)
            if name in LARGE:
                before_hash = time.perf_counter()
                model = verified_path(state, name)
                self.verify_ms = (time.perf_counter()-before_hash)*1000
                if self.moe and installed_bytes(state,name) != payload:
                    raise HipBenchmarkError("weights")
            else:
                model = folder / "model.gguf"
                snapshot_model(state / (name + ".gguf"), model, digest or WEIGHTS[name][2])
            self.process = subprocess.Popen([binary, device, model, str(threads)], cwd=folder, env=env,
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, bufsize=0)
            try:
                reply = self.read(300 if self.moe else 120)
            except Exception as error:
                raise HipBenchmarkError("startup") from error
            if audit is not None and (reply.get("audit") is not True or reply.get("tile")!=tile):
                raise HipBenchmarkError("startup")
            self.draft_protocol = reply.get("draftProtocol",0)
            self.draft_policy = "stream"
            self.draft_diagnostics = reply.get("draftDiagnostics")==1
            self.draft_v2 = self.draft_diagnostics and reply.get("draftRevision")==2
            self.draft_alignment = self.draft_v2 and reply.get("draftAlignment") is True
            self.draft_seed = self.draft_alignment and reply.get("draftSeed") is True
            if text_draft and self.draft_protocol != 3:
                raise HipBenchmarkError("startup")
            if reply.get("textDraft",False) is not text_draft:
                raise HipBenchmarkError("startup")
            if reply.get("draftReplay",False) is not (self.moe and text_draft):
                raise HipBenchmarkError("moeplugin" if self.moe else "startup")
            self.tile=reply.get("tile",512)
            if self.tile not in (512,1024) or (audit is None and reply.get("audit",False) is not False):
                raise HipBenchmarkError("startup")
            if self.moe:
                count, active = reply.get("expertCount"), reply.get("activeExperts")
                if (reply.get("qwen4MoE") is not True or reply.get("prefix") is not False
                        or type(count) is not int or type(active) is not int or not 1 <= active < count <= 65536):
                    raise HipBenchmarkError("moeplugin")
                self.routing = dict(expertCount=count, activeExperts=active)
            # Older plugins keep full prefill. Never infer append support from
            # dense prefix support or expose a chat scope to an audit worker.
            self.continuation = reply.get("continuation",False)
            if type(self.continuation) is not bool or (self.continuation and not allow_append):
                raise HipBenchmarkError("startup")
            # RC20 diverged on both public gfx1151 follow-up workloads.
            # Require deliberate opt-in until the aligned path is qualified.
            default_prefix = "0" if controlled else "1"
            self.prefix_capable = self.continuation or (
                reply.get("prefix") is True and os.environ.get("STRATO_GGML_PREFIX", default_prefix) == "1")
            self.warmup = reply.get("warmup",0)
            if type(self.warmup) not in (int,float) or not 0 <= self.warmup <= 120:
                raise HipBenchmarkError("startup")
            self.layers, self.buffer_mib = reply.get("layers"), reply.get("modelMiB")
            if (reply.get("kv","default") != self.kv or reply.get("protocol") != "STGGML1" or reply.get("device") != device
                    or type(self.layers) is not int or not 1 <= self.layers <= 10000
                    or type(self.buffer_mib) not in (int, float) or not 0 < self.buffer_mib <= 1048576):
                raise HipBenchmarkError("placement")
        except BaseException:
            self.close()
            raise

    def helper(self, provider):
        # The Studio admission lock or the single trial driver owns both pipes.
        from npu_plugins import DraftSession
        if not self.text_draft or self.audit is None:
            raise BadRequest("draft worker required")
        if self.draft_pipe is None or not self.draft_pipe.alive:
            self.draft_pipe = DraftSession(provider)
        return self.draft_pipe

    def close(self):
        if getattr(self,"draft_pipe",None) is not None:
            self.draft_pipe.close()
            self.draft_pipe = None
        if self.process is not None:
            super().close()
        self.tmp.cleanup()

    def complete(self, name, device, messages, budget, *, scope="", draft=None, policy="sync"):
        if name != self.name or device != self.backend or not self.alive:
            raise HipBenchmarkError("startup")
        try:
            frame = pack_messages(messages)
            if self.moe:
                # The text-only template trims completed assistant turns.
                frame = pack_messages([dict(m,content=m["content"].strip()) if m["role"]=="assistant"
                                       else m for m in messages])
        except ValueError as exc:
            raise BadRequest("invalid ChatML input") from exc
        if type(budget) is not int or not 1 <= budget <= 1024:
            raise BadRequest("invalid token budget")
        if self.moe:
            raw = frame
        else:
            prompt = "".join("<|im_start|>" + m["role"] + "\n" + m["content"] + "<|im_end|>\n" for m in messages)
            prompt += "<|im_start|>assistant\n"
            if name.startswith("Qwen3-"):
                prompt += "<think>\n\n</think>\n\n"
            raw = prompt.encode()
        key = " " + scope if self.prefix_capable and re.fullmatch(r"[a-f0-9]{64}", scope) else ""
        if self.audit is not None and key:
            raise BadRequest("audit cannot reuse KV")
        self.audit_ids=None
        if (policy not in ("sync","opportunistic","snapshot","stream","realign","aligned","seeded")
                or policy=="seeded" and not getattr(self,"draft_seed",False)
                or policy=="aligned" and not getattr(self,"draft_alignment",False)
                or policy in ("snapshot","realign") and not self.moe
                or policy=="realign" and not getattr(self,"draft_diagnostics",False)):
            raise BadRequest("invalid draft policy")
        streaming = policy in ("stream","realign","aligned","seeded")
        seeded = False
        rebased = 0
        v2 = getattr(self,"draft_v2",False) is True
        snapshot_limit = 64*device_memory.MIB
        polling = streaming or policy=="opportunistic"
        halted = None
        anchors = []
        first_poll = 5 if self.moe else 1
        arrived = last = polls = 0
        if draft is not None:
            if not self.text_draft or scope or self.audit is None:
                raise BadRequest("text draft requires an isolated audit process")
            key = {"sync":" D","opportunistic":" A","snapshot":" S","stream":" T","realign":" R","aligned":" J","seeded":" K"}[policy]
            if policy=="snapshot" and v2:
                snapshot_limit=snapshot_budget()
                key=f" B {snapshot_limit}"
        field = getattr(self, "field_timing", False)
        deadline = time.monotonic() + 180 if field else None
        response = self.read(180, f"{budget} {len(raw)}{key}\n".encode() + raw)
        if field and response.get("error") != "context":
            try:
                if set(response) != {"firstToken"} or response["firstToken"] is not True:
                    raise HipBenchmarkError("generation")
                if self.on_first is not None:
                    self.on_first()
                response = self.read(deadline-time.monotonic())
            except BaseException:
                self.close()
                raise
        if draft is not None and response.get("error") != "context":
            # Never reuse a process left waiting for the second half of a frame.
            try:
                deadline = time.monotonic()+180
                while True:
                    if polling:
                        if "rebase" in response:
                            data = response["rebase"]
                            if (policy!="realign" or rebased or not arrived or set(response)!={"at","rebase"}
                                    or type(response["at"]) is not int or response["at"]!=last
                                    or budget-last<32 or not isinstance(data,str) or not re.fullmatch(r"(?:[a-f0-9]{2}){1,2048}",data)):
                                raise ValueError("invalid continuation")
                            rebased=last
                            draft(last,bytes.fromhex(data))
                            remaining=deadline-time.monotonic()
                            if remaining<=0:
                                raise HipBenchmarkError("timeout")
                            response=self.read(remaining)
                            continue
                        if streaming and "halt" in response:
                            if (halted or len(response)!=1 or not last or response["halt"] not in
                                    ("rejected","cost","late","behind","prefix","limit")):
                                raise ValueError("invalid stop")
                            halted=response["halt"]
                            draft(None)
                            remaining=deadline-time.monotonic()
                            if remaining<=0:
                                raise HipBenchmarkError("timeout")
                            response=self.read(remaining)
                            break
                        if "poll" not in response:
                            break
                        pos = response["poll"]
                        expected = last+2 if last else first_poll
                        if ("seed" in response and policy == "seeded" and not seeded and not arrived
                                and type(pos) is int and 5 <= pos <= min(15,budget-32)
                                and isinstance(response["seed"],str)
                                and re.fullmatch(r"(?:[a-f0-9]{2}){1,2048}",response["seed"])):
                            prefix = bytes.fromhex(response.pop("seed"))
                        else:
                            prefix = None
                        if (len(response)!=1 or type(pos) is not int or pos>=budget-1
                                or (streaming and (pos>=256 or not last and pos!=first_poll
                                    or last and not expected<=pos<=last+8))
                                or (not streaming and (arrived or pos!=expected or pos>=16))):
                            raise ValueError("invalid poll")
                        if prefix is not None:
                            draft.seed(pos,prefix)
                            seeded = True
                        last = pos
                        polls += 1
                    elif response != {"draft":True} or response["draft"] is not True:
                        raise ValueError("invalid handshake")
                    proposal = draft(pos) if streaming else draft()
                    if polling and proposal is None:
                        frame = b"0\n"
                    else:
                        data = proposal.encode("utf-8")
                        if not 1 <= len(data) <= 4096:
                            raise ValueError("invalid proposal")
                        frame = str(len(data)).encode()+b"\n"+data
                        arrived = arrived or last
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:
                        raise HipBenchmarkError("timeout")
                    response = self.read(remaining,frame)
                    if not polling:
                        break
            except Exception:
                self.close()
                raise
        if response.get("error") == "context":
            raise BadRequest("ggml context exceeded")
        try:
            count, n, first, duration, stop = (response[k] for k in ("generated", "prompt", "first", "seconds", "stop"))
            reused = response.get("reused", 0)
            if type(reused) is not int or not 0 <= reused < n or (reused and not key):
                raise ValueError
            kv = response.get("activeKV",self.kv)
            reset = response.get("kvReset",False)
            if (kv not in ("default","q8_0") or type(reset) is not bool or (reset and reused)
                    or (self.kv!="auto" and (kv!=self.kv or reset))
                    or (self.kv=="auto" and n<1024 and kv!="default")):
                raise ValueError
            selection, decisions = response.get("selection"), response.get("decisions")
            if selection is not None or decisions is not None:
                if selection != self.selection or type(decisions) is not int or decisions != count + int(stop):
                    raise ValueError
            elif self.selection == "verify" or self.sampling:
                raise ValueError
            if draft is not None or self.lookahead or "lookahead" in response:
                if response["lookahead"] is not self.lookahead:
                    raise ValueError
                passes, proposed, accepted, regular, copied = (response[k] for k in
                    ("passes", "proposed", "accepted", "regular", "copied"))
                poly, kept = response.get("polynomial",0), response.get("polyKept",0)
                trials, drawn, hits = (response.get(k,0) for k in ("mcTrials","mcDrawn","mcKept"))
                edge, edge_hit, net, net_hit = (response.get(k,0) for k in ("transitions","transitionKept","neural","neuralKept"))
                external = 0
                if draft is not None:
                    size, wait = response["draftTokens"], response["draftWait"]
                    if polling:
                        limit = min(15,count,budget-2)
                        final_poll = limit if limit%2 else limit-1
                        if final_poll < (5 if self.moe else 1):
                            final_poll = 0
                        if ((not streaming and last != (arrived or final_poll))
                                or streaming and (bool(last)!=bool(final_poll) or response.get("halted")!=halted)
                                or type(response["draftAfter"]) is not int or response["draftAfter"] != arrived
                                or last > count or bool(size)!=bool(arrived)
                                or proposed > max(0,size-arrived)):
                            raise ValueError
                    if (type(size) is not int or not int(not polling) <= size <= budget or type(wait) not in (int,float)
                            or not 0 <= wait <= (duration if polling else first) or not 0 <= proposed < max(1,size)
                            or proposed > budget-2 or not 0 <= accepted <= proposed
                            or not 0 <= response["specPasses"] <= proposed <= 7*response["specPasses"]):
                        raise ValueError
                    if streaming:
                        anchors=response["windows"]
                        if (not isinstance(anchors,list) or len(anchors)!=response["specPasses"]
                                or bool(anchors) and not arrived or (halted=="rejected")!=(accepted<proposed)):
                            raise ValueError
                        end=arrived
                        for i,window in enumerate(anchors):
                            if (not isinstance(window,list) or len(window)!=3
                                    or any(type(x) is not int for x in window)):
                                raise ValueError
                            at,width,window_kept=window
                            if (not end<=at<=last or not 1<=width<=min(2+i*2,7,budget-at-1,size-at-1)
                                    or not 0<=window_kept<=width or window_kept<width and i!=len(anchors)-1
                                    or at+window_kept>=decisions):
                                raise ValueError
                            end=at+window_kept+1
                        if sum(w[1] for w in anchors)!=proposed or sum(w[2] for w in anchors)!=accepted:
                            raise ValueError
                    external = proposed
                elif "draftTokens" in response or "draftWait" in response:
                    raise ValueError
                counts = (passes,proposed,accepted,regular,copied,poly,kept,trials,drawn,hits,edge,edge_hit,net,net_hit)
                if (any(type(x) is not int or x < 0 for x in counts)
                        or edge_hit>edge or net_hit>net or edge+net>passes
                        or kept > poly or hits > drawn or drawn > 3*trials or trials > passes
                        or not 0 <= accepted-kept-hits-edge_hit-net_hit <= regular+copied+external
                        or passes+accepted != decisions-1 or not accepted <= proposed <= passes*7
                        or regular+copied+poly+drawn+edge+net+external != proposed or (not self.lookahead and proposed != external)):
                    raise ValueError
            split = {}
            if draft is not None or "prefillCall" in response:
                keys = ("tokenize","prepare","prefillCall","draftTime","specTime","plainTime")
                values = [response[key] for key in keys]
                spec, stops = response["specPasses"], response["costStops"]
                if (any(type(v) not in (int,float) or not 0 <= v <= 86400 for v in values)
                        or type(spec) is not int or type(stops) is not int
                        or not 0 <= stops*4 <= spec <= response["passes"]
                        or values[2] > first or values[3] > sum(values[4:])+1.e-6
                        or sum(values[4:]) > duration-first+1.e-6):
                    raise ValueError
                split = {key+"Ms":1000*value for key,value in zip(keys,values)}
                split.update(specPasses=spec,costStops=stops,plainPasses=response["passes"]-spec)
            if draft is not None and (getattr(self,"draft_diagnostics",False) or "firstCompared" in response):
                checked, common, anchor = (response[k] for k in ("firstCompared","firstCommon","rebasedAt"))
                if (any(type(v) is not int for v in (checked,common,anchor))
                        or not 0 <= common <= checked <= min(count,size) or anchor!=rebased
                        or anchor and (not checked or budget-anchor<32 or not arrived <= anchor <= last)
                        or anchor and common==checked and anchor==arrived
                        or anchor and anchors and anchors[0][0]<=anchor):
                    raise ValueError("invalid token comparison")
                if streaming and v2:
                    split.update(prefix_receipt(response,arrived,last,size,checked,common,anchor))
                if policy in ("aligned","seeded"):
                    split.update(alignment_receipt(response,arrived,budget,anchors))
                split.update(firstCompared=checked,firstCommon=common,rebasedAt=anchor)
            if draft is not None and self.moe:
                replay, elapsed = response["replayTokens"], response["replaySeconds"]
                # Each block has exactly one anchor in addition to the accepted
                # proposals. Only the final block can contain a rejection.
                expected = n + max(0,arrived-1) + accepted + spec if proposed > accepted else 0
                if streaming and proposed>accepted:
                    # Streaming may leave ordinary GPU passes between accepted blocks.
                    at,_,window_kept=anchors[-1]
                    expected=n+at+window_kept
                restored = 0
                if policy == "snapshot":
                    saved, save, restored = (response[k] for k in ("savedBytes","saveSeconds","restoredTokens"))
                    if (v2 and "snapshotLimitBytes" not in response or
                            type(saved) is not int or not 0 <= saved <= snapshot_limit
                            or type(save) not in (int,float) or not 0 <= save <= duration
                            or type(restored) is not int or restored not in (0,n)
                            or (restored and (not saved or not expected)) or (not proposed and (saved or save))):
                        raise ValueError
                    split.update(savedBytes=saved,saveMs=1000*save,restoredTokens=restored)
                    if getattr(self,"draft_diagnostics",False) or "saveStatus" in response:
                        split.update(snapshot_receipt(response,proposed,expected,restored,saved,elapsed,snapshot_limit))
                if (type(replay) is not int or replay+restored != expected or not 0 <= replay <= n+count
                        or type(elapsed) not in (int,float) or not 0 <= elapsed <= response["specTime"]
                        or (not replay and elapsed)):
                    raise ValueError
                split.update(replayTokens=replay,replayMs=elapsed*1000)
            elif "replayTokens" in response or "replaySeconds" in response:
                raise ValueError
            if "prefillBlocks" in response and (type(response["prefillBlocks"]) is not int or
                    response["prefillBlocks"]!=(n-reused+self.tile-1)//self.tile or
                    type(response.get("vectorDispatched")) is not bool):
                raise ValueError
            if self.audit is not None:
                tile,vector=self.audit
                if (response.get("vectorDispatched") is not vector or reused or self.lookahead or
                        response.get("prefillBlocks")!=(n+tile-1)//tile):
                    raise ValueError
                self.audit_ids=(response["inputIds"],response["outputIds"])
            if field:
                self.audit_ids = response["inputIds"], response["outputIds"]
                self.field_receipt = {k:response[k] for k in ("alignedPrefix","checkpointRequired",
                    "checkpointSaved","checkpointRestored","checkpointFailed")}
                self.field_margins = response.get("margins", [])
                if self.canonical and (response["alignedPrefix"] is not True or reused % self.tile):
                    raise ValueError
            text = bytes.fromhex(response["hex"]).decode(errors="replace")
            if (not text or type(count) is not int or not 1 <= count <= budget or type(stop) is not bool
                    or (not stop and count != budget) or type(n) is not int or not 1 <= n <= 4096-budget
                    or not 0 < first <= duration or not math.isfinite(duration)):
                raise ValueError
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            self.close()
            raise HipBenchmarkError("generation") from exc
        self.timings = dict(firstMs=1000*first,ggmlKV=kv,ggmlReset=reset,ggmlWarmupMs=1000*self.warmup,**self.routing,**split)
        if "prefillBlocks" in response:
            self.timings.update(ggmlTile=self.tile,ggmlBlocks=response["prefillBlocks"],
                                ggmlVector=response.get("vectorDispatched") is True)
        if selection:
            self.timings.update(ggmlSelection=selection, ggmlDecisions=decisions)
        if draft is not None:
            if streaming:
                self.timings.update(halted=halted,lastPoll=last,streamWindows=anchors)
            self.timings.update(draftTokens=size,draftAfter=arrived,draftPolls=polls,draftWaitMs=wait*1000,ggmlPasses=passes,
                                ggmlProposed=proposed,ggmlAccepted=accepted)
        if self.lookahead:
            self.timings.update(ggmlPasses=passes, ggmlProposed=proposed, ggmlAccepted=accepted,
                                ggmlRegular=regular, ggmlCopied=copied, ggmlPolynomial=poly, ggmlPolyAccepted=kept,
                                ggmlTransitions=edge, ggmlTransitionKept=edge_hit, ggmlNeural=net, ggmlNeuralKept=net_hit,
                                ggmlMcTrials=trials, ggmlMcDrawn=drawn, ggmlMcAccepted=hits)
        if count > 1 and duration > first:
            self.timings["decodeRate"] = (count - 1) / (duration - first)
        return dict(text=text, finish_reason="eos" if stop else "length", prompt_tokens=n,
                    native_generated_tokens=count, seconds=duration, reused_tokens=reused)
