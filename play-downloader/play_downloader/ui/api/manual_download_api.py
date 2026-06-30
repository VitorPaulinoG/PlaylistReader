"""`ManualDownloadApi` - bridge JS↔Python para o modo Download Manual.

Análogo a `AutomatedDownloadApi`, mas sem parsing de YAML nem writers de
manifesto: constrói um `Track` diretamente a partir do `form_data` enviado
pelo JS (painel B da aba Manual), cria um `ManualDownloadUseCase` e o
executa em thread dedicada.

Regra crítica (`docs/details/forbidden-patterns.md`, "bloquear a thread
principal do pywebview"): `start_download` NUNCA executa
`ManualDownloadUseCase.execute(...)` na thread que recebeu a chamada do
JS - sempre via `threading.Thread(..., daemon=True).start()`.

Regra crítica (`docs/details/forbidden-patterns.md`, "lógica de negócio
nas classes Api"): esta classe apenas traduz a chamada do JS para o caso
de uso correspondente e o resultado de volta - nenhuma regra de negócio
vive aqui. A validação de formulário feita em `_validate_form_data` é
"rápida" (feedback visual imediato); a validação autoritativa permanece
em `ManualDownloadOptions.__post_init__`.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Callable

import webview

from play_downloader.application.manual_download.manual_download_options import (
    ManualDownloadOptions,
)
from play_downloader.application.manual_download.manual_download_use_case import (
    ManualDownloadUseCase,
)
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.ui.api.webview_download_reporter import WebviewDownloadReporter

if TYPE_CHECKING:
    from play_downloader.domain.ports.metadata_writer import MetadataWriter
    from play_downloader.domain.ports.search_provider import SearchProvider
    from play_downloader.domain.ports.track_downloader import TrackDownloader

logger = logging.getLogger(__name__)


class ManualDownloadApi:
    """Classe `Api` exposta ao JS para o modo Download Manual.

    Recebe via construtor um `window_provider` (closure que retorna a
    `webview.Window` ativa) e os adapters de Infrastructure (DI manual -
    ver `docs/details/code-patterns.md`, "Injeção de Dependência"). Não
    recebe `parser` nem writers de manifesto - Download Manual não usa
    esses (sem YAML, sem relatórios de skipped/unresolved/failed).

    Mantém uma referência à execução em curso (`_abort_event`/
    `_active_reporter`) para que `abort()`/`submit_review_response()`/
    `submit_overwrite_decision()` consigam localizá-la - apenas 1
    execução por vez.
    """

    def __init__(
        self,
        window_provider: Callable[[], webview.Window],
        downloader: TrackDownloader,
        metadata_writer: MetadataWriter,
        search_provider: SearchProvider,
    ) -> None:
        self._window_provider = window_provider
        self._downloader = downloader
        self._metadata_writer = metadata_writer
        self._search_provider = search_provider

        self._abort_event: threading.Event | None = None
        self._active_reporter: WebviewDownloadReporter | None = None

    # --- Property de acesso ao reporter ativo (usada pelo AppApi para roteamento) ---

    @property
    def active_reporter(self) -> WebviewDownloadReporter | None:
        """Retorna o `WebviewDownloadReporter` da execução ativa, ou `None`.

        Permite que `AppApi` roteie `submit_review_response` /
        `submit_overwrite_decision` para o sub-api com reporter ativo,
        sem expor o atributo interno diretamente.
        """
        return self._active_reporter

    # --- Disparo/controle da execução de download ---

    def start_download(self, form_data: dict) -> None:
        """Inicia uma execução de `ManualDownloadUseCase` em thread dedicada.

        `form_data` é o dicionário coletado pelo JS (painel B/D da aba
        Manual), com chaves correspondendo a `title`, `artists`, `album`,
        `position`, `source_url`, `output_dir` e as flags de
        `ManualDownloadOptions`. Faz apenas uma validação "rápida" de
        presença (`_validate_form_data`) para feedback visual imediato.

        NUNCA executa `ManualDownloadUseCase.execute(...)` na thread que
        recebeu esta chamada do JS - sempre via
        `threading.Thread(..., daemon=True).start()` (ver
        `docs/details/forbidden-patterns.md`, "bloquear a thread principal
        do pywebview").
        """
        error = self._validate_form_data(form_data)
        if error is not None:
            logger.warning("start_download recebeu formulário inválido: %s", error)
            return

        track = Track(
            title=form_data["title"],
            artists=list(form_data.get("artists") or []),
            album=form_data.get("album") or None,
            position=int(form_data["position"]) if form_data.get("position") else None,
            source_url=form_data.get("source_url") or None,
        )
        output_dir = Path(form_data["output_dir"])

        try:
            options = ManualDownloadOptions(
                smart_search=bool(form_data.get("smart_search", False)),
                review_search=bool(form_data.get("review_search", False)),
                overwrite=bool(form_data.get("overwrite", False)),
            )
        except DomainError as domain_error:
            logger.warning(
                "start_download: ManualDownloadOptions inválido: %s", domain_error
            )
            return

        abort_event = threading.Event()
        reporter = WebviewDownloadReporter(
            window=self._window_provider(), abort_event=abort_event
        )
        self._abort_event = abort_event
        self._active_reporter = reporter

        use_case = ManualDownloadUseCase(
            downloader=self._downloader,
            metadata_writer=self._metadata_writer,
            search_provider=self._search_provider,
            reporter=reporter,
        )

        thread = threading.Thread(
            target=self._run_use_case,
            args=(use_case, track, output_dir, options),
            daemon=True,
        )
        thread.start()

    def _run_use_case(
        self,
        use_case: ManualDownloadUseCase,
        track: Track,
        output_dir: Path,
        options: ManualDownloadOptions,
    ) -> None:
        """Executa o caso de uso na thread dedicada criada por `start_download`.

        Qualquer `DomainError` levantada durante a execução é capturada
        aqui (a borda externa, ver `docs/details/code-patterns.md`) e
        apenas logada. `KeyboardInterrupt` (abort cooperativo) já é
        tratado internamente por `ManualDownloadUseCase.execute`. Ao
        final (sucesso ou erro), limpa `_active_reporter` para que
        `AppApi` saiba que não há mais execução ativa.
        """
        try:
            use_case.execute(track, output_dir, options)
        except DomainError as domain_error:
            logger.error(
                "Execução de Download Manual falhou: %s", domain_error
            )
        finally:
            self._active_reporter = None

    @staticmethod
    def _validate_form_data(form_data: dict) -> str | None:
        """Validação rápida de presença de campos obrigatórios.

        Apenas feedback visual imediato - nunca a fonte de verdade (ver
        `docs/details/code-patterns.md`, "Validação de Input"). Title e
        output_dir são os únicos campos obrigatórios para iniciar o
        download.
        """
        if not form_data.get("title"):
            return "title é obrigatório."
        if not form_data.get("output_dir"):
            return "output_dir é obrigatório."
        return None

    def abort(self) -> None:
        """Sinaliza abort cooperativo para a execução em curso.

        Seta exatamente o `abort_event` da execução em curso - sem
        efeito caso nenhuma execução tenha sido iniciada ainda.
        """
        if self._abort_event is not None:
            self._abort_event.set()

    # --- Respostas do usuário aos callbacks bloqueantes do Reporter ---

    def submit_review_response(self, action: str) -> None:
        """Desserializa `action` para `ReviewAction` e libera `review_candidate`.

        Delega ao `WebviewDownloadReporter` ativo. No-op quando não há
        execução ativa. Uma string fora dos valores válidos do Enum é
        tratada sem deixar `ValueError` cru propagar para o JS - apenas
        logada.
        """
        if self._active_reporter is None:
            logger.warning(
                "submit_review_response('%s') chamado sem execução ativa.", action
            )
            return

        try:
            review_action = ReviewAction(action)
        except ValueError:
            logger.warning("submit_review_response recebeu valor inválido: %r", action)
            return

        self._active_reporter.submit_review_response(review_action)

    def submit_overwrite_decision(self, decision: str) -> None:
        """Desserializa `decision` para `OverwriteDecision` e libera `confirm_overwrite`.

        Delega ao `WebviewDownloadReporter` ativo. No-op quando não há
        execução ativa. Uma string fora dos valores válidos do Enum é
        tratada sem deixar `ValueError` cru propagar para o JS - apenas
        logada.
        """
        if self._active_reporter is None:
            logger.warning(
                "submit_overwrite_decision('%s') chamado sem execução ativa.",
                decision,
            )
            return

        try:
            overwrite_decision = OverwriteDecision(decision)
        except ValueError:
            logger.warning(
                "submit_overwrite_decision recebeu valor inválido: %r", decision
            )
            return

        self._active_reporter.submit_overwrite_decision(overwrite_decision)
