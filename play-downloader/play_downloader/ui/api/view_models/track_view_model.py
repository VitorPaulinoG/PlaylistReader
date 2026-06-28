"""ViewModel que traduz `Track`/`DownloadResult` para `dict` JSON-serializável.

Réplica, em formato `dict` puro, do comportamento de `TrackRowViewModel`
(`playlist_downloader_ui/view_models/track_row_view_model.py`, Qt) - mapeia
uma `Track` (estado inicial, ainda sem resultado) ou um `DownloadResult`
(estado final de uma faixa processada por `AutomatedDownloadUseCase`) para
uma linha da tabela de progresso (painel D) consumida pelo JS.
"""

from __future__ import annotations

from dataclasses import dataclass

from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.track import Track


@dataclass(frozen=True, slots=True)
class TrackViewModel:
    """Constrói payloads JSON-serializáveis a partir de `Track`/`DownloadResult`."""

    @staticmethod
    def from_track(track: Track, index: int, total_tracks: int) -> dict:
        """Payload de notificação de início de processamento de uma faixa.

        Usado por `WebviewDownloadReporter.on_track_started` (e variantes
        fire-and-forget que ainda não têm um `DownloadResult` pronto).
        """
        return {
            "title": track.title,
            "artists": list(track.artists),
            "album": track.album,
            "position": track.position,
            "index": index,
            "total_tracks": total_tracks,
        }

    @staticmethod
    def from_result(result: DownloadResult, index: int, total_tracks: int) -> dict:
        """Payload de uma linha já concluída da tabela de progresso.

        `status` é serializado via `.value` (nunca o objeto `Enum` cru) e
        `output_path` via `str(...)` (nunca o objeto `Path` cru).
        """
        track = result.track
        return {
            "title": track.title,
            "artists": list(track.artists),
            "album": track.album,
            "position": track.position,
            "index": index,
            "total_tracks": total_tracks,
            "status": result.status.value,
            "output_path": str(result.output_path) if result.output_path else None,
            "error": result.error,
        }
