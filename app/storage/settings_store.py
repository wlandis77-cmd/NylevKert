from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.identity import APP_SLUG, LEGACY_APP_SLUG
from app.storage.database import Database


class SettingsStore:
    """Stores non-secret settings in SQLite and API keys in keyring when possible."""

    KEYRING_SERVICE = APP_SLUG
    LEGACY_KEYRING_SERVICE = LEGACY_APP_SLUG

    def __init__(self, db: Database, fallback_secret_path: Path | str = "data/local_secrets.json") -> None:
        self.db = db
        self.fallback_secret_path = Path(fallback_secret_path)
        self._keyring_available = self._check_keyring()

    @property
    def keyring_available(self) -> bool:
        return self._keyring_available

    def get(self, key: str, default: str = "") -> str:
        row = self.db.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        return str(row["value"]) if row else default

    def set(self, key: str, value: str) -> None:
        self.db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def delete(self, key: str) -> None:
        self.db.execute("DELETE FROM settings WHERE key = ?", (key,))

    def get_bool(self, key: str, default: bool = False) -> bool:
        value = self.get(key, "1" if default else "0")
        return value.lower() in {"1", "true", "yes", "on"}

    def set_api_key(self, provider: str, api_key: str) -> None:
        provider_key = self._provider_key(provider)
        if self._keyring_available:
            try:
                import keyring  # type: ignore

                keyring.set_password(self.KEYRING_SERVICE, provider_key, api_key)
                self._remove_fallback_secret(provider_key)
                return
            except Exception:
                self._keyring_available = False
        secrets = self._read_fallback_secrets()
        secrets[provider_key] = api_key
        self._write_fallback_secrets(secrets)

    def get_api_key(self, provider: str) -> str:
        provider_key = self._provider_key(provider)
        if self._keyring_available:
            try:
                import keyring  # type: ignore

                api_key = keyring.get_password(self.KEYRING_SERVICE, provider_key) or ""
                if not api_key and self.LEGACY_KEYRING_SERVICE != self.KEYRING_SERVICE:
                    api_key = keyring.get_password(self.LEGACY_KEYRING_SERVICE, provider_key) or ""
                return api_key
            except Exception:
                self._keyring_available = False
        return str(self._read_fallback_secrets().get(provider_key, ""))

    def remove_api_key(self, provider: str) -> None:
        provider_key = self._provider_key(provider)
        if self._keyring_available:
            try:
                import keyring  # type: ignore

                services = [self.KEYRING_SERVICE]
                if self.LEGACY_KEYRING_SERVICE not in services:
                    services.append(self.LEGACY_KEYRING_SERVICE)
                for service in services:
                    try:
                        keyring.delete_password(service, provider_key)
                    except Exception:
                        pass
            except Exception:
                pass
        self._remove_fallback_secret(provider_key)

    def _provider_key(self, provider: str) -> str:
        return f"{provider.strip().lower()}_api_key"

    def _check_keyring(self) -> bool:
        try:
            import keyring  # type: ignore

            backend = keyring.get_keyring()
            return backend is not None
        except Exception:
            return False

    def _read_fallback_secrets(self) -> dict[str, Any]:
        if not self.fallback_secret_path.exists():
            return {}
        try:
            return json.loads(self.fallback_secret_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _write_fallback_secrets(self, data: dict[str, Any]) -> None:
        self.fallback_secret_path.parent.mkdir(parents=True, exist_ok=True)
        self.fallback_secret_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _remove_fallback_secret(self, provider_key: str) -> None:
        secrets = self._read_fallback_secrets()
        if provider_key in secrets:
            secrets.pop(provider_key)
            self._write_fallback_secrets(secrets)
