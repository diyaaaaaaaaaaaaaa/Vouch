"""The only file that talks to Google. The key never appears in anything it says."""

import json
import os

from google import genai
from google.genai import types

from vouch.agents.brain import AiLimit, AiUnavailable

DEFAULT_MODEL = "gemini-helium"
TIMEOUT_MS = 90_000
MAX_OUTPUT_TOKENS = 8192


def _worth_waiting(status: int | None, error: Exception) -> bool:
    """A limit, a busy server or a dropped connection may pass. A bad key will not."""
    if status is None:
        return any(word in type(error).__name__ for word in ("Connection", "Connect", "Timeout"))
    return status == 429 or status >= 500


class Gemini:
    def __init__(self, api_key: str, model: str, base_url: str = "") -> None:
        if not api_key:
            raise AiUnavailable("GEMINI_API_KEY is not set: put it in .env")
        self._key = api_key
        self.model = model
        options = types.HttpOptions(
            timeout=TIMEOUT_MS,
            base_url=base_url or None,
            # No hidden retries: each one would use up the free limit unseen.
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        self._client = genai.Client(api_key=api_key, http_options=options)

    @classmethod
    def from_environment(cls) -> "Gemini":
        return cls(
            os.environ.get("GEMINI_API_KEY", ""),
            os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL,
            os.environ.get("GEMINI_BASE_URL", ""),  # only tests set this, to a fake server
        )

    def _redact(self, text: str) -> str:
        return text.replace(self._key, "***")

    def require_no_key(self, data: object) -> None:
        if self._key in json.dumps(data):
            raise AiUnavailable("refusing to save an answer that contains the API key")

    def ask_json(self, system: str, prompt: str, schema: dict) -> dict:
        """An answer that is not a JSON object comes back as {}, and fails the checks."""
        try:
            reply = self._client.interactions.create(
                model=self.model,
                system_instruction=system,
                input=prompt,
                response_format={
                    "type": "text", "mime_type": "application/json", "schema": schema,
                },
                generation_config={"max_output_tokens": MAX_OUTPUT_TOKENS},
                store=False,  # Google keeps no copy of the conversation
            )
        except Exception as error:  # the SDK raises several unrelated families
            status = getattr(error, "status_code", None) or getattr(error, "code", None)
            message = self._redact(f"{type(error).__name__}: {error}")[:300]
            raise (AiLimit if _worth_waiting(status, error) else AiUnavailable)(message) from None  # "from None": the original may hold the key
        try:
            answer = json.loads(reply.output_text or "")
        except ValueError:
            return {}
        return answer if isinstance(answer, dict) else {}
