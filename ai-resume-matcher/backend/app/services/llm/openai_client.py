import json
import time
from typing import Any

import httpx
from pydantic import BaseModel

from app.services.llm.base import LLMClient, LLMError


class OpenAILLMClient(LLMClient):
    provider = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_retries: int,
        retry_backoff_seconds: float,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | type[Any],
    ) -> dict[str, Any]:
        payload = self._base_payload(system_prompt, user_prompt)
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": self._json_schema_payload(response_schema),
        }

        content = self._request(payload)
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMError(
                "OpenAI returned invalid JSON.",
                provider=self.provider,
            ) from exc

        if not isinstance(parsed, dict):
            raise LLMError(
                "OpenAI returned JSON that was not an object.",
                provider=self.provider,
            )

        return parsed

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        return self._request(self._base_payload(system_prompt, user_prompt))

    def _base_payload(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

    def _request(self, payload: dict[str, Any]) -> str:
        last_error: LLMError | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = httpx.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=self.timeout_seconds,
                )
            except httpx.TimeoutException as exc:
                last_error = LLMError(
                    "OpenAI request timed out.",
                    provider=self.provider,
                    retryable=True,
                )
                self._sleep_before_retry(attempt)
                if attempt >= self.max_retries:
                    raise last_error from exc
                continue
            except httpx.RequestError as exc:
                last_error = LLMError(
                    "OpenAI request failed.",
                    provider=self.provider,
                    retryable=True,
                )
                self._sleep_before_retry(attempt)
                if attempt >= self.max_retries:
                    raise last_error from exc
                continue

            if response.is_success:
                return self._extract_content(response)

            retryable = response.status_code in {408, 409, 429, 500, 502, 503, 504}
            last_error = LLMError(
                self._error_message(response),
                provider=self.provider,
                status_code=response.status_code,
                retryable=retryable,
            )
            if not retryable or attempt >= self.max_retries:
                raise last_error

            self._sleep_before_retry(attempt)

        if last_error is not None:
            raise last_error

        raise LLMError("OpenAI request failed.", provider=self.provider)

    def _extract_content(self, response: httpx.Response) -> str:
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise LLMError(
                "OpenAI returned an unexpected response shape.",
                provider=self.provider,
                status_code=response.status_code,
            ) from exc

        if not isinstance(content, str):
            raise LLMError(
                "OpenAI returned empty content.",
                provider=self.provider,
                status_code=response.status_code,
            )

        return content

    def _sleep_before_retry(self, attempt: int) -> None:
        if attempt >= self.max_retries:
            return

        delay = self.retry_backoff_seconds * (2**attempt)
        if delay > 0:
            time.sleep(delay)

    def _error_message(self, response: httpx.Response) -> str:
        try:
            error = response.json().get("error", {})
        except json.JSONDecodeError:
            return "OpenAI request failed."

        message = error.get("message")
        if isinstance(message, str) and message:
            return message

        return "OpenAI request failed."

    def _json_schema_payload(
        self, response_schema: dict[str, Any] | type[Any]
    ) -> dict[str, Any]:
        if isinstance(response_schema, type) and issubclass(response_schema, BaseModel):
            return {
                "name": response_schema.__name__,
                "schema": response_schema.model_json_schema(),
                "strict": True,
            }

        if not isinstance(response_schema, dict):
            raise LLMError(
                "response_schema must be a dict or Pydantic model class.",
                provider=self.provider,
            )

        if "schema" in response_schema:
            return response_schema

        return {
            "name": response_schema.get("title", "response"),
            "schema": response_schema,
            "strict": True,
        }
