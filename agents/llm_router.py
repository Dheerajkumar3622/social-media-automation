"""Multi-provider free LLM router with automatic fallback and JSON parsing."""

import json
import os
import re
from typing import Any

import requests
from google import genai
from google.genai import types

from agents.utils import retry_call

GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
    "gemini-3-flash-preview",
]


def _extract_json(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object from raw model output."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    return json.loads(cleaned)


def _call_gemini(prompt: str, model_name: str, api_key: str, temperature: float) -> dict[str, Any]:
    client = genai.Client(api_key=api_key)

    def _run() -> dict[str, Any]:
        resp = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=temperature,
                max_output_tokens=900,
            ),
        )
        raw = (resp.text or "").strip()
        if not raw:
            raise ValueError(f"Empty response from {model_name}")
        return _extract_json(raw)

    return retry_call(_run, f"Gemini ({model_name})", attempts=3, delay=2.0)


def _call_openai_compat(
    endpoint: str, api_key: str, model_name: str, prompt: str, temperature: float, label: str
) -> dict[str, Any]:
    def _run() -> dict[str, Any]:
        resp = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model_name,
                "messages": [
                    {"role": "system", "content": "Return strictly valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": temperature,
                "max_tokens": 900,
            },
            timeout=30,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return _extract_json(content)

    return retry_call(_run, label, attempts=2, delay=2.0)


def call_llm_json(prompt: str, temperature: float = 0.7) -> dict[str, Any]:
    """Invoke Gemini primary/lite models with optional Groq and GitHub Models fallbacks."""
    errors: list[str] = []

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        for model_name in GEMINI_MODELS:
            try:
                return _call_gemini(prompt, model_name, gemini_key, temperature)
            except Exception as exc:
                errors.append(f"{model_name}: {exc}")

    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            return _call_openai_compat(
                "https://api.groq.com/openai/v1/chat/completions",
                groq_key,
                "llama-3.3-70b-versatile",
                prompt,
                temperature,
                "Groq fallback",
            )
        except Exception as exc:
            errors.append(f"groq: {exc}")

    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if gh_token:
        try:
            return _call_openai_compat(
                "https://models.inference.ai.azure.com/chat/completions",
                gh_token,
                "gpt-4o-mini",
                prompt,
                temperature,
                "GitHub Models fallback",
            )
        except Exception as exc:
            errors.append(f"github-models: {exc}")

    raise RuntimeError("All LLM providers failed: " + " | ".join(errors))
