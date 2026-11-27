"""
LLM Client for Groq API with JSON mode and bounded retry.
"""
import os
import json
import time
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"

class LLMClient:
    """
    Lightweight Groq client supporting JSON mode, timeouts,
    and bounded exponential backoff on HTTP 429 and transient errors.
    """
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 30.0,
        max_tries: int = 3
    ):
        self.api_key = (api_key or os.getenv("GROQ_API_KEY", "")).strip()
        self.model = (model or os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)).strip()
        self.timeout = timeout
        self.max_tries = max_tries
        self._groq_client = None

    def _get_client(self):
        if self._groq_client is None:
            from groq import Groq
            self._groq_client = Groq(api_key=self.api_key, timeout=self.timeout)
        return self._groq_client

    def complete_json(self, prompt: str) -> Dict[str, Any]:
        """
        Executes a Groq chat completion in JSON mode with bounded retries.
        Returns the parsed JSON response dictionary.
        """
        client = self._get_client()
        backoff = 1.0

        for attempt in range(1, self.max_tries + 1):
            try:
                response = client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are an expert financial payment ledger auditor. "
                                "Respond strictly with a valid JSON object matching the requested schema."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.0,
                    response_format={"type": "json_object"},
                )
                raw_content = response.choices[0].message.content or "{}"
                return json.loads(raw_content)
            except Exception as e:
                status_code = getattr(e, "status_code", None)
                resp = getattr(e, "response", None)
                if resp is not None and status_code is None:
                    status_code = getattr(resp, "status_code", None)

                retry_after = None
                if resp is not None and hasattr(resp, "headers"):
                    try:
                        retry_after = float(resp.headers.get("retry-after", 0))
                    except (ValueError, TypeError):
                        retry_after = None

                is_rate_limit = (
                    status_code == 429
                    or "rate_limit" in str(e).lower()
                    or "429" in str(e)
                )
                is_transient = status_code in (500, 502, 503, 504) or is_rate_limit

                if attempt < self.max_tries and is_transient:
                    sleep_time = (
                        retry_after
                        if (retry_after is not None and retry_after > 0)
                        else backoff
                    )
                    logger.warning(
                        f"Groq API call attempt {attempt} failed ({e}). Retrying in {sleep_time:.1f}s..."
                    )
                    time.sleep(sleep_time)
                    backoff *= 2.0
                else:
                    logger.error(
                        f"Groq API call failed after {attempt} attempts: {e}"
                    )
                    raise
