# SPDX-License-Identifier: EUPL-1.2
"""Opt-in local text providers. No user-controlled destinations or redirects."""
import base64
import http.client
import json
import os
import re
import time

from reference_service import BadRequest, Unavailable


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
    def __init__(self, kind, base):
        match = re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})(/(?:api/)?v1)/?", base)
        if not match or not 1 <= int(match[1]) <= 65535:
            raise ValueError(f"Invalid {kind} loopback base URL")
        self.kind, self.port, self.path = kind, int(match[1]), match[2]

    def connection(self, timeout):
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)

    def request(self, suffix, body=None):
        link = self.connection(180 if body else 3)
        try:
            endpoint = "/api/chat" if self.kind == "ollama" and suffix == "/api/chat" else self.path + suffix
            link.request("POST" if body else "GET", endpoint,
                         json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
            response = link.getresponse()
            if response.status != 200:
                raise Unavailable("provider rejected request")
            raw = response.read(1048577)
            if len(raw) > 1048576:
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
        lemonade = self.kind == "lemonade"
        data = self.request("/health" if lemonade else "/models")
        rows = data.get("all_models_loaded" if lemonade else "data")
        if not isinstance(rows, list):
            raise Unavailable("invalid local model inventory")
        result = {}
        for row in rows[:128]:
            if not isinstance(row, dict):
                continue
            name = row.get("model_name" if lemonade else "id")
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/+-]{0,159}", name):
                continue
            device = "provider"
            if lemonade:
                device = row.get("device")
                if (row.get("type") != "llm" or row.get("loaded") is not True
                        or row.get("backend_alive") is not True or not isinstance(device, str)
                        or not re.fullmatch(r"(cpu|gpu|npu)(\|(cpu|gpu|npu)){0,2}", device)):
                    continue
            result[name] = self.kind + ":" + device
        return result

    def complete(self, name, device, messages, budget):
        if self.inventory().get(name) != device:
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
        if self.inventory().get(name) != device or result.get("model") != name:
            raise Unavailable("provider model or device changed")
        try:
            choice = result["choices"][0]
            text, reason = choice["message"]["content"], choice["finish_reason"]
            count, prompt = result["usage"]["completion_tokens"], result["usage"]["prompt_tokens"]
            if (not isinstance(text, str) or not text or len(text.encode()) > 65536
                    or type(count) is not int or not 1 <= count <= budget
                    or type(prompt) is not int or not 1 <= prompt <= 1048576
                    or reason not in ("stop", "length") or reason == "length" and count != budget):
                raise ValueError
        except (ValueError, TypeError, IndexError, KeyError) as exc:
            raise Unavailable("invalid provider response or missing usage") from exc
        return dict(text=text, finish_reason="eos" if reason == "stop" else "length",
                    prompt_tokens=prompt, native_generated_tokens=count, seconds=seconds)


def configured():
    result = {}
    for kind in ("lemonade", "openai", "ollama", "llamacpp", "vllm"):
        base = os.environ.get("STRATO_" + kind.upper() + "_BASE")
        if base:
            result[kind] = LocalProvider(kind, base)
    return result


class ProviderModel:
    def __init__(self, provider, name, backend, messages):
        self.provider, self.name, self.backend = provider, name, backend
        self.messages = messages

    def complete(self, messages, budget):
        return self.provider.complete(self.name, self.backend, messages, budget)

    def stream(self, operation, prompt, n, emit, cancelled):
        if operation != "chatml" or not self.messages:
            raise BadRequest("chat messages required")
        result = self.complete(self.messages, n)
        text = result.pop("text")
        if cancelled.is_set():
            result["finish_reason"] = "cancelled"
            text = ""
        emit(dict(type="completion", text=text, generated_tokens=result["native_generated_tokens"]))
        return result
