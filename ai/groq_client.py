"""
ai/groq_client.py

Multi-key Groq client with automatic key rotation and retry.

Why this exists:
Groq's free/dev tier rate-limits per API key (requests/min, tokens/min,
requests/day). With many students hitting /practice, /mocktest etc. at once,
a single key gets throttled fast. This client pools N keys (you said 3) and
rotates to the next key whenever it sees a 429 (rate limit) or 5xx error,
so the bot keeps serving users instead of crashing.

Usage:
    from ai.groq_client import GroqRotator

    groq = GroqRotator()  # reads GROQ_API_KEY_1/2/3 from env
    result = groq.chat(
        system_prompt=PHASE_2_MCQ_GENERATION,
        user_prompt=some_context,
        json_mode=True,
    )
"""

import os
import time
import json
import random
import logging
import requests
from itertools import cycle
from dataclasses import dataclass, field

logger = logging.getLogger("groq_client")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Models: pick a fast one for MCQ generation, a smarter one for explanations/plans.
# Check https://console.groq.com/docs/models for current model IDs before deploying —
# Groq deprecates/renames models fairly often.
DEFAULT_MODEL = os.getenv("GROQ_MODEL_DEFAULT", "llama-3.3-70b-versatile")
FAST_MODEL = os.getenv("GROQ_MODEL_FAST", "llama-3.1-8b-instant")


@dataclass
class KeyState:
    key: str
    cooldown_until: float = 0.0   # epoch time; skip this key until then
    fail_count: int = 0


class GroqRotator:
    def __init__(self, keys=None, max_retries=None):
        keys = keys or [
            os.getenv("GROQ_API_KEY_1"),
            os.getenv("GROQ_API_KEY_2"),
            os.getenv("GROQ_API_KEY_3"),
        ]
        keys = [k for k in keys if k]  # drop empty/missing
        if not keys:
            raise RuntimeError(
                "No Groq API keys found. Set GROQ_API_KEY_1 / _2 / _3 in .env"
            )

        self.states = [KeyState(key=k) for k in keys]
        self._ring = cycle(range(len(self.states)))
        self.max_retries = max_retries or len(self.states) * 2

    # ---- internal helpers -------------------------------------------------

    def _next_index(self):
        """Return index of the next key that isn't on cooldown, else the
        soonest-to-recover key."""
        now = time.time()
        # Try one full lap of the ring for a free key
        for _ in range(len(self.states)):
            i = next(self._ring)
            if self.states[i].cooldown_until <= now:
                return i
        # All keys cooling down -> pick the one that recovers soonest
        return min(range(len(self.states)), key=lambda i: self.states[i].cooldown_until)

    def _mark_rate_limited(self, idx, retry_after=None):
        wait = retry_after if retry_after else min(60, 2 ** self.states[idx].fail_count)
        self.states[idx].cooldown_until = time.time() + wait
        self.states[idx].fail_count += 1
        logger.warning("Groq key #%s rate-limited, cooling down %.1fs", idx, wait)

    def _mark_success(self, idx):
        self.states[idx].fail_count = 0

    # ---- public API ---------------------------------------------------

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = DEFAULT_MODEL,
        temperature: float = 0.4,
        max_tokens: int = 2048,
        json_mode: bool = True,
    ) -> dict:
        """
        Sends one chat completion request, rotating keys on failure.
        Returns parsed JSON (dict) if json_mode=True, else raw text (str).
        Raises RuntimeError if every key/attempt fails.
        """
        last_error = None

        for attempt in range(self.max_retries):
            idx = self._next_index()
            key = self.states[idx].key

            payload = {
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}

            try:
                resp = requests.post(
                    GROQ_URL,
                    headers={
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=30,
                )
            except requests.RequestException as e:
                last_error = e
                logger.warning("Network error on key #%s: %s", idx, e)
                time.sleep(1)
                continue

            if resp.status_code == 200:
                self._mark_success(idx)
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                if json_mode:
                    return self._safe_json(content)
                return content

            if resp.status_code == 429:
                retry_after = resp.headers.get("retry-after")
                self._mark_rate_limited(
                    idx, float(retry_after) if retry_after else None
                )
                last_error = RuntimeError(f"429 rate limited on key #{idx}")
                continue

            if resp.status_code in (401, 403):
                # Bad/expired key: cool it down hard, don't burn retries on it
                self.states[idx].cooldown_until = time.time() + 3600
                last_error = RuntimeError(f"Key #{idx} unauthorized: {resp.text[:200]}")
                continue

            if 500 <= resp.status_code < 600:
                self._mark_rate_limited(idx, retry_after=2 ** attempt)
                last_error = RuntimeError(f"Groq {resp.status_code}: {resp.text[:200]}")
                continue

            # Other 4xx -> don't retry, it's a bad request (fix the prompt)
            raise RuntimeError(f"Groq request failed ({resp.status_code}): {resp.text[:300]}")

        raise RuntimeError(f"All Groq keys exhausted after {self.max_retries} attempts. Last error: {last_error}")

    @staticmethod
    def _safe_json(text: str) -> dict:
        text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # last resort: try to locate the outermost {...}
            start, end = text.find("{"), text.rfind("}")
            if start != -1 and end != -1:
                return json.loads(text[start:end + 1])
            raise
