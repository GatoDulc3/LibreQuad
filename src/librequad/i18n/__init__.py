"""Bilingual (ES/EN) runtime internationalization manager for LibreQuad."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

SUPPORTED_LANGUAGES: tuple[str, ...] = ("es", "en")
_I18N_DIR = Path(__file__).resolve().parent


class I18nManager:
    """Lightweight hot-swappable translation manager with observer callbacks."""

    def __init__(self, default_lang: str = "es") -> None:
        self._catalogs: dict[str, dict[str, str]] = {}
        self._listeners: list[Callable[[str], None]] = []
        self._load_builtin_catalogs()
        if default_lang not in self._catalogs:
            raise ValueError(f"Unsupported language '{default_lang}'. Expected one of {SUPPORTED_LANGUAGES}.")
        self._current_lang = default_lang

    def _load_builtin_catalogs(self) -> None:
        for lang in SUPPORTED_LANGUAGES:
            catalog_path = _I18N_DIR / f"{lang}.json"
            with catalog_path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            self._catalogs[lang] = {str(k): str(v) for k, v in data.items()}

    @property
    def language(self) -> str:
        return self._current_lang

    @property
    def available_languages(self) -> tuple[str, ...]:
        return SUPPORTED_LANGUAGES

    def set_language(self, lang: str) -> None:
        lang_norm = lang.strip().lower()
        if lang_norm not in self._catalogs:
            raise ValueError(f"Unsupported language '{lang}'. Supported: {SUPPORTED_LANGUAGES}")
        if lang_norm == self._current_lang:
            return
        self._current_lang = lang_norm
        for callback in list(self._listeners):
            callback(self._current_lang)

    def subscribe(self, callback: Callable[[str], None]) -> Callable[[], None]:
        """Register a listener called when the active language changes; returns an unsubscribe fn."""
        self._listeners.append(callback)

        def _unsubscribe() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)

        return _unsubscribe

    def tr(self, key: str, **kwargs: object) -> str:
        """Translate key in active language, falling back to English and then the raw key."""
        template = (
            self._catalogs.get(self._current_lang, {}).get(key)
            or self._catalogs.get("en", {}).get(key)
            or key
        )
        if kwargs:
            try:
                return template.format(**kwargs)
            except (KeyError, ValueError):
                return template
        return template


_DEFAULT_MANAGER = I18nManager(default_lang="es")


def get_i18n() -> I18nManager:
    return _DEFAULT_MANAGER


def set_language(lang: str) -> None:
    _DEFAULT_MANAGER.set_language(lang)


def get_language() -> str:
    return _DEFAULT_MANAGER.language


def tr(key: str, **kwargs: object) -> str:
    return _DEFAULT_MANAGER.tr(key, **kwargs)
