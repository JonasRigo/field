import http.client, json, time
from .context import assemble
from .validation import validate, check_support


class Client:
    def __init__(self, key, seconds=60, guard=None):
        self.guard = guard
        self.key = key
        self.until = time.monotonic() + seconds

    def post(self, path, data=None):
        if self.guard:
            self.guard()
        left = self.until - time.monotonic()
        if left <= 0:
            raise TimeoutError()
        conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=left)
        try:
            conn.request(
                "GET" if data is None else "POST",
                path,
                None if data is None else json.dumps(data).encode(),
                {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + self.key,
                },
            )
            r = conn.getresponse()
            if r.status != 200:
                raise RuntimeError(f"{path} HTTP {r.status}")
            body = r.read(1048577)
            if len(body) > 1048576:
                raise ValueError("oversized response")
            return json.loads(body)
        finally:
            conn.close()

    def count(self, prompt):
        tokens = self.post(
            "/tokenize", dict(content=prompt, add_special=True, parse_special=True)
        )["tokens"]
        if (
            not isinstance(tokens, list)
            or not tokens
            or any(type(t) != int for t in tokens)
        ):
            raise ValueError("token counting unavailable")
        return len(tokens)

    def complete(self, messages, schema, limit):
        payload = dict(
            model="field-local",
            messages=messages,
            temperature=0,
            stream=False,
            max_tokens=limit,
            response_format={"type": "json_object", "schema": schema},
        )
        choice = self.post("/v1/chat/completions", payload)["choices"][0]
        if (
            choice["finish_reason"] != "stop"
            or choice["message"]["role"] != "assistant"
        ):
            raise ValueError("incomplete answer")
        return choice["message"]["content"]

    def probe(self):
        schema = obj(ready={"type": "boolean", "enum": [True]})
        reply = self.complete(
            [dict(role="user", content='Return {"ready":true}')], schema, 32
        )
        if json.loads(reply) != {"ready": True}:
            raise ValueError("schema probe failed")

    def answer(self, q, items):
        messages, n = assemble(self, q, items)
        claim = obj(
            text={"type": "string"},
            sources={
                "type": "array",
                "minItems": 1,
                "maxItems": n,
                "items": {"type": "string", "enum": [f"E{i+1}" for i in range(n)]},
            },
        )
        schema = obj(
            status={"type": "string", "enum": ["answered", "insufficient"]},
            claims={"type": "array", "items": claim, "maxItems": 4},
            clarification={"type": "null"},
        )
        answer = validate(self.complete(messages, schema, 440), n)
        supported = []
        for c in answer.claims:
            try:
                check_support(answer.model_copy(update={"claims": [c]}), items[:n])
            except ValueError:
                continue
            supported.append(c)
        if answer.claims and not supported:
            raise ValueError("no sufficiently supported claims")
        return answer.model_copy(update={"claims": supported}), n


def obj(**props):
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }
