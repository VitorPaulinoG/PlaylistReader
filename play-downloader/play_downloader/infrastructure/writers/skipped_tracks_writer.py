"""Adapter `SkippedTracksWriter` - manifesto das faixas puladas (`SKIPPED`).

Réplica de `playlist_downloader/services/writers/skipped_tracks.py`, com a
diferença documentada em DA-02 (`agents/plan.md`): recebe
`list[DownloadResult]` em vez de `list[Track]` e filtra internamente por
`DownloadStatus.SKIPPED`, em vez de exigir que o chamador já tenha
pré-filtrado a lista.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.infrastructure.writers.manifest_writer import ManifestWriter

_MANIFEST_TYPE = "skipped"


@dataclass(slots=True)
class SkippedTracksWriter:
    """Escreve o manifesto das `Track`s cujo `DownloadResult.status` é `SKIPPED`."""

    _manifest_writer: ManifestWriter = field(default_factory=ManifestWriter)

    def write(
        self,
        output_dir: Path,
        playlist_name: str,
        results: list[DownloadResult],
    ) -> Path | None:
        skipped_tracks = [
            result.track for result in results if result.status is DownloadStatus.SKIPPED
        ]
        return self._manifest_writer.write(output_dir, playlist_name, skipped_tracks, _MANIFEST_TYPE)
