from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import Settings, get_settings

try:
    from redis.exceptions import RedisError
except ModuleNotFoundError:
    RedisError = RuntimeError


class RedisLike(Protocol):
    def get(self, name: str) -> str | bytes | None: ...

    def setex(self, name: str, time: int, value: str) -> object: ...

    def delete(self, *names: str) -> int: ...


class RedisCache:
    key_prefix = "ai-resume-matcher"

    def __init__(self, client: RedisLike, settings: Settings) -> None:
        self.client = client
        self.settings = settings

    def get(self, key: str) -> Any | None:
        try:
            value = self.client.get(key)
        except RedisError:
            return None

        if value is None:
            return None
        if isinstance(value, bytes):
            value = value.decode("utf-8")

        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None

    def set(self, key: str, value: Any, ttl_seconds: int) -> bool:
        if ttl_seconds <= 0:
            return False

        payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
        try:
            self.client.setex(key, ttl_seconds, payload)
        except RedisError:
            return False

        return True

    def delete(self, key: str) -> bool:
        try:
            return self.client.delete(key) > 0
        except RedisError:
            return False

    def parsed_jd_key(self, content_hash: str) -> str:
        return f"{self.key_prefix}:parsed-jd:{content_hash}"

    def get_parsed_jd(self, content_hash: str) -> dict[str, Any] | None:
        value = self.get(self.parsed_jd_key(content_hash))
        return value if isinstance(value, dict) else None

    def set_parsed_jd(self, content_hash: str, value: dict[str, Any]) -> bool:
        return self.set(
            self.parsed_jd_key(content_hash),
            value,
            self.settings.redis_cache_parsed_jd_ttl_seconds,
        )

    def delete_parsed_jd(self, content_hash: str) -> bool:
        return self.delete(self.parsed_jd_key(content_hash))

    def market_analysis_key(
        self,
        *,
        target_role: str,
        location: str | None,
        jd_content_hashes: list[str],
    ) -> str:
        key_payload = {
            "target_role": target_role.strip().casefold(),
            "location": location.strip().casefold() if location else None,
            "jd_set_hash": _hash_json(sorted(jd_content_hashes)),
        }
        return f"{self.key_prefix}:market-analysis:{_hash_json(key_payload)}"

    def get_market_analysis(
        self,
        *,
        target_role: str,
        location: str | None,
        jd_content_hashes: list[str],
    ) -> dict[str, Any] | None:
        value = self.get(
            self.market_analysis_key(
                target_role=target_role,
                location=location,
                jd_content_hashes=jd_content_hashes,
            )
        )
        return value if isinstance(value, dict) else None

    def set_market_analysis(
        self,
        *,
        target_role: str,
        location: str | None,
        jd_content_hashes: list[str],
        value: dict[str, Any],
    ) -> bool:
        return self.set(
            self.market_analysis_key(
                target_role=target_role,
                location=location,
                jd_content_hashes=jd_content_hashes,
            ),
            value,
            self.settings.redis_cache_market_analysis_ttl_seconds,
        )

    def delete_market_analysis(
        self,
        *,
        target_role: str,
        location: str | None,
        jd_content_hashes: list[str],
    ) -> bool:
        return self.delete(
            self.market_analysis_key(
                target_role=target_role,
                location=location,
                jd_content_hashes=jd_content_hashes,
            )
        )

    def llm_response_key(
        self,
        *,
        model: str | None,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | type[Any] | None = None,
    ) -> str:
        key_payload = {
            "model": model,
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "response_schema": _schema_fingerprint(response_schema),
        }
        return f"{self.key_prefix}:llm-response:{_hash_json(key_payload)}"

    def get_llm_response(
        self,
        *,
        deterministic: bool,
        model: str | None,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | type[Any] | None = None,
    ) -> Any | None:
        if not deterministic:
            return None

        return self.get(
            self.llm_response_key(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
            )
        )

    def set_llm_response(
        self,
        *,
        deterministic: bool,
        model: str | None,
        system_prompt: str,
        user_prompt: str,
        value: Any,
        response_schema: dict[str, Any] | type[Any] | None = None,
    ) -> bool:
        if not deterministic:
            return False

        return self.set(
            self.llm_response_key(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
            ),
            value,
            self.settings.redis_cache_llm_response_ttl_seconds,
        )

    def delete_llm_response(
        self,
        *,
        model: str | None,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | type[Any] | None = None,
    ) -> bool:
        return self.delete(
            self.llm_response_key(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
            )
        )


@lru_cache
def get_redis_cache() -> RedisCache:
    settings = get_settings()
    try:
        from redis import Redis
    except ModuleNotFoundError:
        client = _UnavailableRedis()
    else:
        client = Redis.from_url(settings.redis_url, decode_responses=True)
    return RedisCache(client, settings)


def _hash_json(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _schema_fingerprint(response_schema: dict[str, Any] | type[Any] | None) -> Any:
    if response_schema is None:
        return None
    if isinstance(response_schema, dict):
        return response_schema
    if hasattr(response_schema, "model_json_schema"):
        return response_schema.model_json_schema()
    return str(response_schema)


class _UnavailableRedis:
    def get(self, name: str) -> None:
        raise RedisError("redis package is not installed")

    def setex(self, name: str, time: int, value: str) -> None:
        raise RedisError("redis package is not installed")

    def delete(self, *names: str) -> int:
        raise RedisError("redis package is not installed")


__all__ = ["RedisCache", "RedisLike", "get_redis_cache"]
