from abc import ABC, abstractmethod
from typing import Any


class LLMError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        provider: str,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable


class LLMClient(ABC):
    @abstractmethod
    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | type[Any],
    ) -> dict[str, Any]:
        """Generate a JSON object matching the requested response schema."""

    @abstractmethod
    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        """Generate plain text."""


class MockLLMClient(LLMClient):
    def __init__(
        self,
        *,
        json_response: dict[str, Any] | None = None,
        text_response: str = "",
    ) -> None:
        self.json_response = json_response or {}
        self.text_response = text_response
        self.calls: list[dict[str, Any]] = []

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | type[Any],
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "method": "generate_json",
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "response_schema": response_schema,
            }
        )
        return self.json_response

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append(
            {
                "method": "generate_text",
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
            }
        )
        return self.text_response
