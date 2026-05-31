from __future__ import annotations

from app.core.config import Settings
from app.services.cache import RedisCache


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    def get(self, name: str) -> str | None:
        return self.values.get(name)

    def setex(self, name: str, time: int, value: str) -> bool:
        self.values[name] = value
        self.ttls[name] = time
        return True

    def delete(self, *names: str) -> int:
        deleted = 0
        for name in names:
            if name in self.values:
                deleted += 1
                del self.values[name]
                self.ttls.pop(name, None)
        return deleted


def test_cache_get_set_delete_json_with_ttl() -> None:
    redis = FakeRedis()
    cache = RedisCache(redis, Settings())

    assert cache.get("missing") is None
    assert cache.set("example", {"skills": ["Python"]}, ttl_seconds=30) is True
    assert redis.ttls["example"] == 30
    assert cache.get("example") == {"skills": ["Python"]}

    assert cache.delete("example") is True
    assert cache.get("example") is None


def test_parsed_jd_cache_uses_content_hash_ttl() -> None:
    redis = FakeRedis()
    settings = Settings(redis_cache_parsed_jd_ttl_seconds=123)
    cache = RedisCache(redis, settings)

    value = {"role_title": "Backend Engineer", "must_have_skills": ["Python"]}

    assert cache.set_parsed_jd("hash-1", value) is True
    assert cache.get_parsed_jd("hash-1") == value
    assert redis.ttls[cache.parsed_jd_key("hash-1")] == 123
    assert cache.delete_parsed_jd("hash-1") is True
    assert cache.get_parsed_jd("hash-1") is None


def test_market_analysis_cache_key_uses_normalized_jd_set() -> None:
    cache = RedisCache(
        FakeRedis(),
        Settings(redis_cache_market_analysis_ttl_seconds=60),
    )
    value = {
        "target_role": "AI Engineer",
        "location": "Tokyo",
        "skill_frequency": {"Python": 2},
        "common_requirements": ["Python"],
        "common_nice_to_have_skills": [],
        "competition_level": "medium",
        "market_summary": "summary",
    }

    assert cache.set_market_analysis(
        target_role=" AI Engineer ",
        location="Tokyo",
        jd_content_hashes=["hash-b", "hash-a"],
        value=value,
    )

    assert (
        cache.get_market_analysis(
            target_role="ai engineer",
            location="tokyo",
            jd_content_hashes=["hash-a", "hash-b"],
        )
        == value
    )


def test_llm_response_cache_requires_deterministic_flag() -> None:
    redis = FakeRedis()
    cache = RedisCache(redis, Settings(redis_cache_llm_response_ttl_seconds=45))
    schema = {"title": "Answer", "type": "object"}

    assert (
        cache.set_llm_response(
            deterministic=False,
            model="model-a",
            system_prompt="system",
            user_prompt="user",
            response_schema=schema,
            value={"answer": "ignored"},
        )
        is False
    )
    assert redis.values == {}
    assert (
        cache.get_llm_response(
            deterministic=False,
            model="model-a",
            system_prompt="system",
            user_prompt="user",
            response_schema=schema,
        )
        is None
    )

    assert cache.set_llm_response(
        deterministic=True,
        model="model-a",
        system_prompt="system",
        user_prompt="user",
        response_schema=schema,
        value={"answer": "cached"},
    )
    assert (
        cache.get_llm_response(
            deterministic=True,
            model="model-a",
            system_prompt="system",
            user_prompt="user",
            response_schema=schema,
        )
        == {"answer": "cached"}
    )
