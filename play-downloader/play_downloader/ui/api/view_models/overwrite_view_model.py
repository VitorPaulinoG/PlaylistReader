"""ViewModel que traduz o conflito de overwrite para `dict` JSON-serializável.

Payload do callback bloqueante `confirm_overwrite` (modal de Overwrite, ver
DA-09 em `agents/plan.md`) - sem precedente direto no legado Qt (o fluxo de
overwrite desta reescrita é uma decisão nova desta sprint), mas seguindo o
mesmo padrão dos demais ViewModels deste pacote.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from play_downloader.domain.entities.track import Track


@dataclass(frozen=True, slots=True)
class OverwriteViewModel:
    """Constrói payloads JSON-serializáveis a partir de `Track` + caminho existente."""

    @staticmethod
    def from_track(track: Track, existing_path: Path) -> dict:
        """Payload do callback bloqueante `confirm_overwrite`.

        `existing_path` é sempre serializado via `str(...)` (nunca o objeto
        `Path` cru).
        """
        return {
            "track_title": track.display_title,
            "existing_path": str(existing_path),
        }
