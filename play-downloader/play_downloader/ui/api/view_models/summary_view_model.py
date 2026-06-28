"""ViewModel que traduz `DownloadSummary` para `dict` JSON-serializável.

Payload da notificação fire-and-forget `on_collection_finished` (painel E,
contadores de resumo) - `DownloadSummary` é o DTO de agregação de
`application/automated_download/` (DA-07 em `agents/plan.md`), nunca uma
Entity de `domain/`.
"""

from __future__ import annotations

from dataclasses import dataclass

from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
)


@dataclass(frozen=True, slots=True)
class SummaryViewModel:
    """Constrói payloads JSON-serializáveis a partir de `DownloadSummary`."""

    @staticmethod
    def from_summary(summary: DownloadSummary) -> dict:
        """Payload de `on_collection_finished` (4 contadores do painel E).

        Não inclui `results`/manifest paths - o painel E desta sprint exibe
        apenas os 4 contadores agregados (`agents/spec.md` Seção 9), e
        `DownloadResult`/`Path` não são serializáveis sem tradução adicional
        que nenhum critério de aceitação desta task exige.
        """
        return {
            "label": summary.label,
            "total_tracks": summary.total_tracks,
            "downloaded_count": summary.downloaded_count,
            "skipped_count": summary.skipped_count,
            "unresolved_count": summary.unresolved_count,
            "failed_count": summary.failed_count,
        }
