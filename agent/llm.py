"""اتصال به مدل. همهٔ پاسخ‌ها باید JSON معتبر باشند."""
from __future__ import annotations

import json
import os
import re


class LLMError(Exception):
    """خطای قابل‌فهم برای کاربر (اتصال، کلید، یا پاسخ نامعتبر)."""


def parse_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError("پاسخ مدل JSON معتبر نبود.") from e


class ClaudeClient:
    def __init__(self, model: str | None = None):
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("ANTHROPIC_API_KEY تنظیم نشده است. فایل .env را بررسی کن.")
        import anthropic  # وارد کردن تنبل: برای تست‌ها لازم نیست

        self._client = anthropic.Anthropic(api_key=key)
        self.model = model or os.getenv("AGENT_MODEL", "claude-sonnet-5-5")
        self.last_request_id = None

    def ask_json(self, system: str, user: str):
        try:
            msg = self._client.messages.create(
                model=self.model,
                max_tokens=2000,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except Exception as e:  # شبکه، سهمیه، کلید نامعتبر ...
            raise LLMError(f"خطا در اتصال به مدل: {e}") from e
        self.last_request_id = getattr(msg, "_request_id", None)
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return parse_json(text)


class LazyClient:
    """کلاینت فقط وقتی ساخته می‌شود که واقعاً لازم باشد (مثلاً پوشهٔ خالی نیازی به کلید ندارد)."""

    def __init__(self):
        self._real = None

    def ask_json(self, system: str, user: str):
        if self._real is None:
            self._real = ClaudeClient()
        return self._real.ask_json(system, user)
