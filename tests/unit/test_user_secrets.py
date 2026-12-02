from __future__ import annotations

import sys
from types import ModuleType
from uuid import uuid4

import pytest
from pydantic import SecretStr

from market_intelligence.core.config import Settings
from market_intelligence.services import user_secrets


@pytest.fixture(autouse=True)
def provide_asyncpg_type_module(monkeypatch):
    # The repository imports asyncpg only for type annotations; these tests
    # exercise the credential policy without a live PostgreSQL dependency.
    monkeypatch.setitem(sys.modules, "asyncpg", ModuleType("asyncpg"))


class EmptyCredentialPool:
    async def fetch(self, query, user_id):
        return []


class PersonalCredentialPool:
    async def fetch(self, query, user_id):
        return [
            {
                "provider": "groq",
                "encrypted_api_key": "encrypted-value",
                "key_hint": "1234",
            }
        ]


def _settings():
    return Settings(
        _env_file=None,
        POSTGRES_PASSWORD=SecretStr("test-postgres-password"),
        groq_api_key=SecretStr("server-groq-key"),
        openai_api_key=SecretStr("server-openai-key"),
    )


@pytest.mark.asyncio
async def test_removed_personal_keys_do_not_fall_back_to_server_keys():
    effective = await user_secrets.apply_user_provider_credentials(
        _settings(), EmptyCredentialPool(), uuid4()
    )
    assert effective.groq_api_key is None
    assert effective.openai_api_key is None


@pytest.mark.asyncio
async def test_anonymous_execution_does_not_inherit_server_cloud_keys():
    effective = await user_secrets.apply_user_provider_credentials(
        _settings(), object(), None
    )
    assert effective.groq_api_key is None
    assert effective.openai_api_key is None


@pytest.mark.asyncio
async def test_saved_personal_key_overrides_server_key(monkeypatch):
    monkeypatch.setattr(
        user_secrets,
        "decrypt_provider_key",
        lambda settings, value: "personal-groq-key",
    )
    effective = await user_secrets.apply_user_provider_credentials(
        _settings(), PersonalCredentialPool(), uuid4()
    )
    assert effective.groq_api_key.get_secret_value() == "personal-groq-key"
    assert effective.openai_api_key is None
