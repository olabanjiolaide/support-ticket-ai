"""Optional local pattern masks with length-preserving Unicode offsets."""

import json
import re
from starlette.responses import JSONResponse

CONTACT = re.compile(
    r"(?<![\w.])[\w.%+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?<!\d)\+?\d(?:[ .()-]*\d){9,14}(?!\d)"
)


def redact(data):
    if isinstance(data, str):
        return CONTACT.sub(lambda m: "*" * len(m[0]), data)
    if isinstance(data, list):
        return [redact(item) for item in data]
    if isinstance(data, dict):
        return {k: redact(v) for k, v in data.items()}
    return data


def review_prompt(text: str) -> str | None:
    if re.search(r"\b(panicking|desperate|in distress|terrified)\b", text, re.I):
        return "Ask a human reviewer to confirm the immediate impact and next action."
    if re.search(
        r"(?:\b(?:great|fantastic|wonderful)\b.{0,50}\b(?:again|broken|failed|charged twice)\b|/s\s*$)",
        text,
        re.I,
    ):
        return "Possible sarcasm. Confirm the reported problem with the customer."
    if re.search(
        r"\b(?:unknown error code|newly launched|just released|undocumented error)\b",
        text,
        re.I,
    ):
        return "Confirm the product version and error code before routing."
    return None


class RedactPII:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        if (
            headers.get(b"content-type", b"").split(b";")[0].strip().lower()
            != b"application/json"
        ):
            return await JSONResponse({"detail": "JSON required for redaction"}, 415)(
                scope, receive, send
            )
        raw = bytearray()
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            raw.extend(msg.get("body", b""))
            if len(raw) > 262144:
                return await JSONResponse({"detail": "Request too large"}, 413)(
                    scope, receive, send
                )
            if not msg.get("more_body"):
                break
        try:
            body = json.dumps(redact(json.loads(raw)), allow_nan=False).encode()
        except (ValueError, RecursionError):
            return await JSONResponse({"detail": "Invalid JSON"}, 400)(
                scope, receive, send
            )
        sent = False

        async def masked():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        updated = [(k, v) for k, v in scope["headers"] if k != b"content-length"]
        updated.append((b"content-length", str(len(body)).encode()))
        await self.app(dict(scope, headers=updated), masked, send)
