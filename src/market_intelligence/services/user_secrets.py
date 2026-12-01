"""Encryption helpers for user-managed provider API keys."""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from market_intelligence.core.config import Settings


def _fernet(settings: Settings) -> Fernet:
    configured = settings.user_settings_encryption_key
    if configured is not None and configured.get_secret_value().strip():
        key = configured.get_secret_value().strip().encode("ascii")
        try:
            return Fernet(key)
        except (ValueError, TypeError) as exc:
            raise RuntimeError("USER_SETTINGS_ENCRYPTION_KEY must be a valid Fernet key.") from exc

    key_path = settings.user_settings_key_path
    key_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        key = key_path.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(key)
        try:
            key_path.chmod(0o600)
        except OSError:
            pass
    try:
        return Fernet(key)
    except (ValueError, TypeError) as exc:
        raise RuntimeError(
            f"Invalid user settings encryption key at {key_path}."
        ) from exc


def encrypt_provider_key(settings: Settings, api_key: str) -> str:
    return _fernet(settings).encrypt(api_key.encode("utf-8")).decode("ascii")


def decrypt_provider_key(settings: Settings, encrypted_value: str) -> str:
    try:
        return _fernet(settings).decrypt(encrypted_value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise RuntimeError("Unable to decrypt a saved provider API key. Check the encryption key.") from exc


async def apply_user_provider_credentials(
    settings: Settings,
    pool: Any,
    user_id: UUID | None,
) -> Settings:
    """Apply only this user's saved keys; never inherit shared cloud keys."""

    # A user's absence of a saved key is meaningful. Clear server-level keys
    # before applying any user credentials, including when a key was removed
    # after a job was queued but before a worker started it.
    updates: dict[str, Any] = {
        "groq_api_key": None,
        "openai_api_key": None,
    }
    model_copy = getattr(settings, "model_copy", None)
    if user_id is None:
        # Some worker unit tests use an opaque object as a settings sentinel.
        # Production Settings is a Pydantic model and always takes this copy path.
        return model_copy(update=updates) if callable(model_copy) else settings

    if not callable(model_copy):
        raise TypeError("Provider credentials require a validated Settings instance.")

    from market_intelligence.db.repositories.user_settings import get_provider_credentials

    records = await get_provider_credentials(pool, user_id)
    for record in records:
        provider = record["provider"]
        if provider not in {"groq", "openai"}:
            continue
        field = f"{provider}_api_key"
        updates[field] = SecretStr(
            decrypt_provider_key(settings, record["encrypted_api_key"])
        )

    return model_copy(update=updates)
