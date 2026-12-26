# SPDX-License-Identifier: EUPL-1.2
"""Opt-in local text providers. No user-controlled destinations or redirects."""
import base64
import http.client
import json
import os
import re
import time

from reference_service import BadRequest, Unavailable, phase_rates


def capabilities(kind, name):
    key = kind + "/" + name
    inputs = []
    for mode, env in (("image", "STRATO_VISION_MODELS"), ("audio", "STRATO_AUDIO_MODELS")):
        if kind == "ollama" and mode == "audio":
            continue
        if key in {x.strip() for x in os.environ.get(env, "").split(",")}:
            inputs.append(mode)
    return inputs


def attach(profile, messages, media):
    # Only the last user turn may carry inline media. No URLs or local paths.
    model = profile.get("model")
    if not isinstance(model, str) or not isinstance(media, dict) or set(media) != {"mime", "data"}:
        raise BadRequest("invalid media")
    kind, _, name = model.partition("/")
    mime, data = media["mime"], media["data"]
    if (kind not in ("openai","lemonade","llamacpp","vllm","ollama")
            or not isinstance(mime, str) or mime not in ("image/png","image/jpeg","image/webp","audio/wav","audio/mpeg")
            or not isinstance(data, str) or not 1 <= len(data) <= 4*1024**2
            or mime.split("/")[0] not in capabilities(kind, name)
            or not isinstance(profile.get("device"), str) or not profile["device"].startswith(kind+":")):
        raise BadRequest("unsupported media or provider")
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError as exc:
        raise BadRequest("invalid base64") from exc
    if not {"image/png":raw.startswith(b"\x89PNG\r\n\x1a\n"),
            "image/jpeg":raw.startswith(b"\xff\xd8\xff"),
            "image/webp":raw[:4]==b"RIFF" and raw[8:12]==b"WEBP",
            "audio/wav":raw[:4]==b"RIFF" and raw[8:12]==b"WAVE",
            "audio/mpeg":raw.startswith((b"ID3",b"\xff\xfb",b"\xff\xf3",b"\xff\xf2"))}[mime]:
        raise BadRequest("invalid media signature")
    last = messages[-1]
    if kind == "ollama":
        last["images"] = [data]
    else:
        part = (dict(type="image_url", image_url={"url":f"data:{mime};base64,{data}"})
                if mime.startswith("image/") else
                dict(type="input_audio", input_audio=dict(data=data, format="wav" if mime=="audio/wav" else "mp3")))
        last["content"] = [dict(type="text", text=last["content"]), part]


class LocalProvider:
    generation_timeout = 180

    def __init__(self, kind, base):
        match = re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})(/(?:api/)?v1)/?", base)
        if not match or not 1 <= int(match[1]) <= 65535:
            raise ValueError(f"Invalid {kind} loopback base URL")
        self.kind, self.port, self.path = kind, int(match[1]), match[2]

    def connection(self, timeout):
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)

    def request(self, suffix, body=None):
        maintenance = self.kind == "lemonade" and suffix in ("/load","/unload","/install","/delete")
        catalog = self.kind == "lemonade" and suffix in ("/system-info","/models?show_all=true")
        limit = (16 if catalog else 1)*1048576
        timeout = self.generation_timeout if suffix == "/chat/completions" else 180
        link = self.connection(1800 if maintenance else 12 if catalog else timeout if body else 3)
        try:
            endpoint = "/api/chat" if self.kind == "ollama" and suffix == "/api/chat" else self.path + suffix
            link.request("POST" if body else "GET", endpoint,
                         json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
            response = link.getresponse()
            if response.status != 200:
                raise Unavailable("provider rejected request")
            raw = response.read(limit+1)
            if len(raw) > limit:
                raise Unavailable("provider reply too large")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError
            return data
        except (ValueError, RecursionError, OSError, http.client.HTTPException) as exc:
            raise Unavailable("local provider unavailable") from exc
        finally:
            link.close()

    def inventory(self):
        if self.kind == "lemonade":
            from lemonade_worker import Lemonade
            return Lemonade.inventory(self)
        rows = self.request("/models").get("data")
        if not isinstance(rows, list):
            raise Unavailable("invalid local model inventory")
        return {row["id"]: self.kind + ":provider" for row in rows[:128]
                if isinstance(row, dict) and isinstance(row.get("id"), str)
                and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/+-]{0,159}", row["id"])}

    def binding(self, name):
        return self.inventory().get(name), (name,)

    def complete(self, name, device, messages, budget):
        binding = self.binding(name)
        if not device or binding[0] != device:
            raise Unavailable("requested model or device unavailable")
        start = time.monotonic()
        if self.kind == "ollama":
            options = dict(temperature=0, num_predict=budget)
            request = dict(model=name, messages=messages, stream=False, options=options)
            if "qwen" in name.lower():
                request["think"] = False
            result = self.request("/api/chat", request)
            if result.get("done") is not True:
                raise Unavailable("incomplete Ollama reply")
            result["choices"] = [dict(message=result.get("message"), finish_reason=result.get("done_reason"))]
            result["usage"] = dict(completion_tokens=result.get("eval_count"), prompt_tokens=result.get("prompt_eval_count"))
        else:
            request = dict(model=name, messages=messages, max_tokens=budget, stream=False, temperature=0)
            if self.kind in ("vllm", "llamacpp") and "qwen" in name.lower():
                request["chat_template_kwargs"] = {"enable_thinking": False}
            result = self.request("/chat/completions", request)
        seconds = time.monotonic() - start
        if self.binding(name) != binding:
            raise Unavailable("provider model or device changed")
        if result.get("model") not in binding[1]:
            raise Unavailable("unexpected response model")
        try:
            choice = result["choices"][0]
            text, reason = choice["message"]["content"], choice["finish_reason"]
            count, prompt = result["usage"]["completion_tokens"], result["usage"]["prompt_tokens"]
            if self.kind=="lemonade" and (text is None or isinstance(text,str) and not text.strip()):
                raise Unavailable("empty NPU response")
            if (not isinstance(text, str) or not text or len(text.encode()) > 65536
                    or type(count) is not int or not 1 <= count <= budget
                    or type(prompt) is not int or not 1 <= prompt <= 1048576
                    or reason not in ("stop", "length") or reason == "length" and count != budget):
                raise ValueError
        except (ValueError, TypeError, IndexError, KeyError) as exc:
            raise Unavailable("invalid provider response or missing usage") from exc
        phases = {}
        # Use provider-measured durations only. Network time is not decode time.
        if self.kind=="ollama":
            for key, field, tokens in (("prompt_eval_duration","prompt_tps",prompt),
                                       ("eval_duration","response_tps",count)):
                ns=result.get(key)
                if type(ns) is int and 0 < ns < 86400*10**9:
                    phases[field]=tokens*1e9/ns
        elif self.kind=="lemonade" and len(binding[1])==2:
            for key, field in (("prefill_speed_tps","prompt_tps"),("decoding_speed_tps","response_tps")):
                rate = result["usage"].get(key)
                if type(rate) in (int,float) and 0 < rate < 1e9:
                    phases[field] = rate
        elif isinstance(result.get("timings"),dict):
            timing=result["timings"]
            for prefix, field in (("prompt","prompt_tps"),("predicted","response_tps")):
                rate=timing.get(prefix+"_per_second")
                n,ms=timing.get(prefix+"_n"),timing.get(prefix+"_ms")
                if type(rate) in (int,float) and 0<rate<1e9:
                    phases[field]=rate
                elif type(n) is int and 0<n<=1048576 and type(ms) in (int,float) and 0<ms<86400000:
                    phases[field]=1000*n/ms
        return dict(text=text, **phases, finish_reason="eos" if reason == "stop" else "length",
                    prompt_tokens=prompt, native_generated_tokens=count, seconds=seconds)


def configured():
    result = {}
    from npu_plugins import ROOT
    if not (ROOT / "plugins").exists() and os.environ.get("STRATO_LEMONADE_BASE"):
        from lemonade_worker import Lemonade
        result["lemonade"] = Lemonade("lemonade", os.environ["STRATO_LEMONADE_BASE"])
    for kind in ("openai", "ollama", "llamacpp", "vllm"):
        base = os.environ.get("STRATO_" + kind.upper() + "_BASE")
        if base:
            result[kind] = LocalProvider(kind, base)
    return result


class ProviderModel:
    def __init__(self, provider, name, backend, messages):
        self.provider, self.name, self.backend = provider, name, backend
        self.messages = messages
        self.prefix_scope = ""

    def complete(self, messages, budget):
        if self.prefix_scope and getattr(self.provider, "prefix_capable", False):
            return self.provider.complete(self.name, self.backend, messages, budget, scope=self.prefix_scope)
        return self.provider.complete(self.name, self.backend, messages, budget)

    def stream(self, operation, prompt, n, emit, cancelled):
        if operation != "chatml" or not self.messages:
            raise BadRequest("chat messages required")
        result = self.complete(self.messages, n)
        text = result.pop("text")
        if getattr(self.provider,"backend","").startswith("stratotensor-ggml-"):
            first=self.provider.timings.get("firstMs",0)*.001
            if first>0:
                result.update(phase_rates(result["prompt_tokens"]-result.get("reused_tokens",0),
                                          result["native_generated_tokens"],first,result["seconds"]-first))
        if cancelled.is_set():
            result["finish_reason"] = "cancelled"
            text = ""
        emit(dict(type="completion", text=text, generated_tokens=result["native_generated_tokens"]))
        return result
