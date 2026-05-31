import httpx
import pytest

from app.core.config import Settings
from app.services.llm import LLMError, MockLLMClient, OpenAILLMClient, create_llm_client


def test_mock_llm_client_records_calls() -> None:
    client = MockLLMClient(
        json_response={"ok": True},
        text_response="done",
    )

    assert client.generate_json("system", "user", {"type": "object"}) == {"ok": True}
    assert client.generate_text("system", "user") == "done"
    assert [call["method"] for call in client.calls] == [
        "generate_json",
        "generate_text",
    ]


def test_factory_creates_mock_client() -> None:
    settings = Settings(llm_provider="mock")

    assert isinstance(create_llm_client(settings), MockLLMClient)


def test_factory_requires_openai_configuration() -> None:
    settings = Settings(llm_provider="openai")

    with pytest.raises(LLMError) as exc_info:
        create_llm_client(settings)

    assert exc_info.value.provider == "openai"


def test_openai_client_generates_json(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[dict[str, object]] = []

    def fake_post(url: str, **kwargs: object) -> httpx.Response:
        assert url == "https://api.openai.com/v1/chat/completions"
        requests.append(kwargs)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"name": "Jane"}',
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    client = OpenAILLMClient(
        api_key="test-key",
        model="test-model",
        timeout_seconds=3.0,
        max_retries=0,
        retry_backoff_seconds=0,
    )

    result = client.generate_json(
        "system",
        "user",
        {"type": "object", "properties": {"name": {"type": "string"}}},
    )

    assert result == {"name": "Jane"}
    assert requests[0]["timeout"] == 3.0
    payload = requests[0]["json"]
    assert isinstance(payload, dict)
    assert payload["model"] == "test-model"
    assert payload["response_format"]["type"] == "json_schema"


def test_openai_client_retries_transient_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def fake_post(url: str, **kwargs: object) -> httpx.Response:
        assert url == "https://api.openai.com/v1/chat/completions"
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, json={"error": {"message": "rate limited"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ok"}}]},
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    client = OpenAILLMClient(
        api_key="test-key",
        model="test-model",
        timeout_seconds=3.0,
        max_retries=1,
        retry_backoff_seconds=0,
    )

    assert client.generate_text("system", "user") == "ok"
    assert calls == 2
