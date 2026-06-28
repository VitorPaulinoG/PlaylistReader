"""`WebviewDownloadReporter` - implementação concreta do Port `DownloadReporter`.

Implementa, via duck typing (sem herança formal de `typing.Protocol`), os 9
métodos de `play_downloader.domain.ports.download_reporter.DownloadReporter`
para a camada de UI baseada em `pywebview` - réplica exata do esqueleto de
código documentado na Seção 5 ("Implementação de Referência (Frontend)") de
`agents/plan.md`, e do mecanismo de `threading.Event` já validado em
`playlist_downloader_ui/adapters/ui_download_reporter.py` (legado Qt),
trocando Qt Signals por `window.evaluate_js` + `CustomEvent` do DOM (DA-14).

Nenhuma referência a PySide6/Qt existe neste módulo - apenas `pywebview`
(`webview.Window`) como dependência de transporte.

3 `threading.Event` isolados (Regra 1, Seção 5 de `agents/plan.md`):
    - `abort_event`: recebido via construtor, nunca criado/limpo por esta
      classe - compartilhado com quem inicia a thread do caso de uso
      (`AutomatedDownloadApi`, fora deste módulo).
    - `_review_event`: aberto/fechado exclusivamente dentro de
      `review_candidate`/`submit_review_response`.
    - `_overwrite_event`: aberto/fechado exclusivamente dentro de
      `confirm_overwrite`/`submit_overwrite_decision`.

Os 3 Events nunca se misturam - liberar um nunca libera ou afeta os outros
dois, mesmo que estejam pendentes simultaneamente.

Contrato de bloqueio (Regra 3, Seção 5 de `agents/plan.md`): `review_candidate`
e `confirm_overwrite` seguem, sem exceção, a sequência `_check_abort()` ->
montar payload -> `_dispatch(...)` -> `<event>.wait()` -> ler resposta
pendente -> `<event>.clear()`. Nunca chamar `.clear()` antes do `wait()`
retornar - inverter essa ordem reintroduz o deadlock documentado no
precedente Qt (comentário extenso em `ui_download_reporter.py` sobre
`clear()` vs. `wait()`).
"""

from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING

from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.ui.api.view_models.candidate_view_model import CandidateViewModel
from play_downloader.ui.api.view_models.overwrite_view_model import OverwriteViewModel
from play_downloader.ui.api.view_models.summary_view_model import SummaryViewModel
from play_downloader.ui.api.view_models.track_view_model import TrackViewModel

if TYPE_CHECKING:
    from pathlib import Path

    import webview

    from play_downloader.application.automated_download.download_summary import (
        DownloadSummary,
    )
    from play_downloader.domain.entities.candidate import Candidate
    from play_downloader.domain.entities.download_result import DownloadResult
    from play_downloader.domain.entities.track import Track


class WebviewDownloadReporter:
    """Implementação concreta (duck typing) de `DownloadReporter` para pywebview.

    Ver a docstring do módulo para o detalhamento completo dos 3
    `threading.Event` isolados e do contrato de bloqueio replicado da
    Seção 5 de `agents/plan.md`.
    """

    def __init__(self, window: webview.Window, abort_event: threading.Event) -> None:
        self._window = window
        self._abort_event = abort_event
        self._review_event = threading.Event()
        self._pending_review_response: ReviewAction | None = None
        self._overwrite_event = threading.Event()
        self._pending_overwrite_decision: OverwriteDecision | None = None

    def _check_abort(self) -> None:
        """Levanta `KeyboardInterrupt` quando o Event de abort está setado.

        Primeira ação de TODOS os 9 métodos deste Port (Regra 2, Seção 5 de
        `agents/plan.md`) - nunca notifica a UI quando o abort já foi
        sinalizado.
        """
        if self._abort_event.is_set():
            raise KeyboardInterrupt()

    def _dispatch(self, event_name: str, payload: dict) -> None:
        """Único ponto que chama `window.evaluate_js` nesta classe (DA-14).

        Despacha um `CustomEvent` no `document` da página com o nome
        `playDownloader:<event_name>` e `detail` contendo `payload`
        serializado em JSON.
        """
        json_payload = json.dumps(payload)
        self._window.evaluate_js(
            f"document.dispatchEvent(new CustomEvent('playDownloader:{event_name}', "
            f"{{ detail: {json_payload} }}))"
        )

    # --- 7 notificações fire-and-forget (nunca bloqueiam a thread chamadora) ---

    def on_collection_started(self, label: str, total_tracks: int) -> None:
        self._check_abort()
        self._dispatch(
            "collectionStarted", {"label": label, "total_tracks": total_tracks}
        )

    def on_track_started(self, index: int, total_tracks: int, track: Track) -> None:
        self._check_abort()
        self._dispatch(
            "trackStarted",
            TrackViewModel.from_track(track, index, total_tracks),
        )

    def on_track_skipped(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self._check_abort()
        self._dispatch(
            "trackSkipped",
            TrackViewModel.from_result(result, index, total_tracks),
        )

    def on_track_downloaded(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self._check_abort()
        self._dispatch(
            "trackDownloaded",
            TrackViewModel.from_result(result, index, total_tracks),
        )

    def on_track_failed(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self._check_abort()
        self._dispatch(
            "trackFailed",
            TrackViewModel.from_result(result, index, total_tracks),
        )

    def on_track_unresolved(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self._check_abort()
        self._dispatch(
            "trackUnresolved",
            TrackViewModel.from_result(result, index, total_tracks),
        )

    def on_collection_finished(self, summary: DownloadSummary) -> None:
        self._check_abort()
        self._dispatch("collectionFinished", SummaryViewModel.from_summary(summary))

    # --- 2 callbacks bloqueantes (Regras 1, 3, 4 e 5 da Seção 5 de agents/plan.md) ---

    def review_candidate(
        self,
        track: Track,
        candidate_index: int,
        total_candidates: int,
        candidate: Candidate,
    ) -> ReviewAction:
        """Bloqueia a thread chamadora até `submit_review_response` ser chamado.

        Segue exatamente a sequência: checar abort -> montar payload ->
        `_dispatch(...)` -> `_review_event.wait()` -> ler resposta pendente
        -> `_review_event.clear()`. Nunca chama `.clear()` antes do `wait()`
        retornar (Regra 3, Seção 5 de `agents/plan.md`).
        """
        self._check_abort()

        payload = CandidateViewModel.from_candidate(
            track, candidate_index, total_candidates, candidate
        )
        self._dispatch("candidateReady", payload)

        self._review_event.wait()
        response = self._pending_review_response

        # Só limpa o Event DEPOIS de ler a resposta pendente - nunca antes
        # do wait() retornar. Ver docstring do módulo / Regra 3 da Seção 5.
        self._review_event.clear()
        self._pending_review_response = None

        return response

    def submit_review_response(self, action: ReviewAction) -> None:
        """Libera `review_candidate` com a resposta do usuário.

        Chamado pela thread principal da aplicação (via `AutomatedDownloadApi`,
        fora deste módulo) quando o JS invoca
        `pywebview.api.submit_review_response(...)` - nunca pela própria
        thread bloqueada em `review_candidate` (Regra 4, Seção 5 de
        `agents/plan.md`).
        """
        self._pending_review_response = action
        self._review_event.set()

    def confirm_overwrite(self, track: Track, existing_path: Path) -> OverwriteDecision:
        """Bloqueia a thread chamadora até `submit_overwrite_decision` ser chamado.

        Segue exatamente a mesma sequência de `review_candidate`, mas usando
        o `_overwrite_event` isolado (nunca o `_review_event`).
        """
        self._check_abort()

        payload = OverwriteViewModel.from_track(track, existing_path)
        self._dispatch("overwriteConflict", payload)

        self._overwrite_event.wait()
        decision = self._pending_overwrite_decision

        # Só limpa o Event DEPOIS de ler a decisão pendente - mesma ordem de
        # review_candidate, nunca antes do wait() retornar.
        self._overwrite_event.clear()
        self._pending_overwrite_decision = None

        return decision

    def submit_overwrite_decision(self, decision: OverwriteDecision) -> None:
        """Libera `confirm_overwrite` com a decisão do usuário.

        Chamado pela thread principal da aplicação (via `AutomatedDownloadApi`,
        fora deste módulo) - nunca pela própria thread bloqueada em
        `confirm_overwrite`.
        """
        self._pending_overwrite_decision = decision
        self._overwrite_event.set()
