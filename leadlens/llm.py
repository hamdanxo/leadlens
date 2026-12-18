"""LLM extraction with schema validation and self-repair.

Works with any OpenAI-compatible chat API: Groq (default, free tier),
OpenAI, or a local model served by Ollama. The model is asked for JSON
that matches the Lead schema; if its answer fails validation, the error
is sent back once so the model can correct itself.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx
from pydantic import ValidationError

from .schema import Lead

SYSTEM_PROMPT = """You extract sales leads for a building materials distributor in the UAE.
Read the customer's message and answer with ONE JSON object that matches this JSON Schema:

{schema}

Rules:
- is_lead is false for spam, job applications, marketing pitches and greetings with no request.
- Copy names, products and numbers exactly as written. Never invent a value: use null instead.
- Phone numbers in international format, e.g. +971501234567.
- summary: one plain line a salesman can read at a glance.
- confidence: how sure you are that the fields are right, from 0 to 1.
Answer with the JSON object only."""

# A transport takes the request payload and returns the model's text reply.
Transport = Callable[[dict], str]


@dataclass
class LLMConfig:
    base_url: str = field(default_factory=lambda: os.getenv("LEADLENS_BASE_URL", "https://api.groq.com/openai/v1"))
    api_key: str | None = field(default_factory=lambda: os.getenv("LEADLENS_API_KEY") or os.getenv("GROQ_API_KEY"))
    model: str = field(default_factory=lambda: os.getenv("LEADLENS_MODEL", "llama-3.3-70b-versatile"))
    timeout: float = 30.0
    max_repairs: int = 1

    @property
    def enabled(self) -> bool:
        # Local servers such as Ollama need no key.
        return bool(self.api_key) or "localhost" in self.base_url or "127.0.0.1" in self.base_url


class LLMError(RuntimeError):
    pass


def http_transport(config: LLMConfig) -> Transport:
    """Send the request to an OpenAI-compatible /chat/completions endpoint."""

    def send(payload: dict) -> str:
        headers = {"Content-Type": "application/json"}
        if config.api_key:
            headers["Authorization"] = f"Bearer {config.api_key}"
        try:
            response = httpx.post(
                f"{config.base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
                timeout=config.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc
        return response.json()["choices"][0]["message"]["content"]

    return send


def build_messages(text: str, hint: Lead | None = None) -> list[dict]:
    schema = json.dumps(Lead.model_json_schema(), indent=None)
    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(schema=schema)}]
    user = f"Customer message:\n\"\"\"\n{text.strip()}\n\"\"\""
    if hint is not None:
        found = hint.model_dump(exclude={"summary", "confidence", "missing"}, exclude_none=True)
        user += f"\n\nFields already found by exact pattern matching (trust these):\n{json.dumps(found, default=str)}"
    messages.append({"role": "user", "content": user})
    return messages


def parse_reply(reply: str) -> Lead:
    """Parse the model's reply, tolerating a ```json code fence around it."""
    cleaned = reply.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[cleaned.find("{"):]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in the reply")
    return Lead.model_validate_json(cleaned[start:end + 1])


def extract(text: str, config: LLMConfig | None = None, transport: Transport | None = None,
            hint: Lead | None = None) -> Lead:
    """Ask the model for a Lead, repairing invalid answers up to `max_repairs` times."""
    config = config or LLMConfig()
    send = transport or http_transport(config)
    messages = build_messages(text, hint)

    for attempt in range(config.max_repairs + 1):
        payload = {
            "model": config.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        reply = send(payload)
        try:
            return parse_reply(reply).fill_missing()
        except (ValidationError, ValueError) as exc:
            if attempt == config.max_repairs:
                raise LLMError(f"model returned invalid JSON after {attempt + 1} attempts: {exc}") from exc
            messages = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": f"That JSON is invalid: {exc}. Reply again with corrected JSON only."},
            ]
    raise LLMError("unreachable")
