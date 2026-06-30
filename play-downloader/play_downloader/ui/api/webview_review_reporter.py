"""`WebviewReviewReporter` - implementação concreta do Port `ReviewReporter`.

Implementa, via duck typing (sem herança formal de `typing.Protocol`), os 3
métodos de `play_downloader.domain.ports.review_reporter.ReviewReporter`
para a camada de UI baseada em `pywebview`.

Despacha eventos `CustomEvent` ao `document` via `window.evaluate_js`, seguindo
o mesmo padrão de `WebviewDownloadReporter` (`playDownloader:<event_name>`).

Diferentemente de `WebviewDownloadReporter`, esta classe **não possui**
`threading.Event` de abort nem callbacks bloqueantes — a feature Revisar
Playlist é somente leitura e não requer interação do usuário durante a
execução (plan.md Q-03, BR-031).
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import webview

    from play_downloader.application.review_playlist.playlist_review_summary import (
        PlaylistReviewSummary,
    )


class WebviewReviewReporter:
    """Adapter de UI que implementa `ReviewReporter` para pywebview.

    Recebe `webview.Window` via construtor e despacha eventos `CustomEvent`
    ao DOM via `window.evaluate_js`. Sem `threading.Event` — nenhum callback
    bloqueante nesta feature (plan.md Q-03).

    Os 3 métodos são fire-and-forget: não bloqueiam a thread chamadora.
    """

    def __init__(self, window: webview.Window) -> None:
        self._window = window

    def _dispatch(self, event_name: str, payload: dict) -> None:
        """Único ponto que chama `window.evaluate_js` nesta classe.

        Despacha um `CustomEvent` no `document` da página com o nome
        `playDownloader:<event_name>` e `detail` contendo `payload`
        serializado em JSON. Mesmo formato de `WebviewDownloadReporter._dispatch`
        e `AppApi._dispatch`.
        """
        self._window.evaluate_js(
            f"document.dispatchEvent(new CustomEvent('playDownloader:{event_name}', "
            f"{{ detail: {json.dumps(payload)} }}))"
        )

    def on_review_started(self, playlist_name: str, total_tracks: int) -> None:
        """Despacha `playDownloader:reviewStarted` ao DOM.

        Chamado pelo `ReviewPlaylistUseCase` antes de iniciar o scan, após
        as validações de `yaml_path` e `output_dir` passarem com sucesso.

        Args:
            playlist_name: Nome da playlist sendo revisada.
            total_tracks: Número total de faixas declaradas no YAML.
        """
        self._dispatch(
            "reviewStarted",
            {
                "playlistName": playlist_name,
                "totalTracks": total_tracks,
            },
        )

    def on_review_finished(self, summary: PlaylistReviewSummary) -> None:
        """Despacha `playDownloader:reviewFinished` ao DOM com o resumo completo.

        Inclui `missingTracks` como lista de objetos `{ title, artists, position }`.
        `artists` é sempre uma lista (mesmo que vazia). `position` pode ser
        `None` — serializado como `null` em JSON.

        Args:
            summary: Resultado agregado da revisão, incluindo faixas faltantes.
        """
        missing_tracks = [
            {
                "title": track.title,
                "artists": list(track.artists),
                "position": track.position,
            }
            for track in summary.missing_tracks
        ]
        self._dispatch(
            "reviewFinished",
            {
                "playlistName": summary.playlist_name,
                "totalTracks": summary.total_tracks,
                "missingCount": summary.missing_count,
                "foundCount": summary.found_count,
                "missingTracks": missing_tracks,
            },
        )

    def on_review_error(self, message: str) -> None:
        """Despacha `playDownloader:reviewError` ao DOM com a mensagem de erro.

        Chamado por `ReviewPlaylistApi._run_use_case` quando o use case
        levanta `DomainError` durante a execução.

        Args:
            message: Mensagem de erro serializada como string.
        """
        self._dispatch("reviewError", {"message": message})
