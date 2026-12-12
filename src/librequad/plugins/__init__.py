"""Optional plugin architecture for LibreQuad (keeps the core application fast and zero-bloat)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from librequad.plugins.ai_assistant import LocalBenthicAIAssistant


def load_ai_assistant_plugin(*, prefer_sklearn: bool = True) -> LocalBenthicAIAssistant | None:
    """Safely load the optional Local Benthic AI Assistant plugin, or return None if unavailable."""
    try:
        from librequad.plugins.ai_assistant import LocalBenthicAIAssistant

        return LocalBenthicAIAssistant(prefer_sklearn=prefer_sklearn)
    except Exception:
        return None
