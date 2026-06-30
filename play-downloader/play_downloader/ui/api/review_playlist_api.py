"""`ReviewPlaylistApi` - bridge JS↔Python para a feature Revisar Playlist.

Expõe o método `start_review` chamado por `pywebview.api.review_start(formData)`
via `AppApi` a partir de `review-playlist.js`. Segue o mesmo padrão de
`AutomatedDownloadApi` e `ManualDownloadApi`.

Regra crítica (`docs/details/forbidden-patterns.md`, "bloquear a thread
principal do pywebview"): `start_review` NUNCA executa
`ReviewPlaylistUseCase.execute(...)` na thread que recebeu a chamada do
JS — sempre via `threading.Thread(..., daemon=True).start()`.

Regra crítica (`docs/details/forbidden-patterns.md`, "lógica de negócio nas
classes Api"): esta classe apenas traduz a chamada do JS para o caso de uso
correspondente. A validação de formulário feita em `_validate_form_data` é
deliberadamente "rápida" (apenas feedback visual imediato).

NÃO implementa `choose_yaml_file` nem `choose_output_dir` — reutilizados de
`AutomatedDownloadApi` via `AppApi` (plan.md §2.3, BR-031).

NÃO usa `threading.Event` de abort — ausente intencionalmente nesta sprint
(abort fora de escopo, plan.md Q-03).
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Callable

import webview

from play_downloader.application.review_playlist.review_playlist_options import (
    ReviewPlaylistOptions,
)
from play_downloader.application.review_playlist.review_playlist_use_case import (
    ReviewPlaylistUseCase,
)
from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.ui.api.webview_review_reporter import WebviewReviewReporter

if TYPE_CHECKING:
    from play_downloader.domain.ports.playlist_parser import PlaylistParser

logger = logging.getLogger(__name__)


class ReviewPlaylistApi:
    """Classe `Api` exposta ao JS para o modo Revisar Playlist.

    Recebe via construtor um `window_provider` (closure que retorna a
    `webview.Window` ativa) e o adapter `PlaylistParser` (DI manual — nunca
    instanciado aqui). O `PlaylistParser` é o mesmo instanciado em
    `webview_app.py` e compartilhado com `AutomatedDownloadApi` (sem duplicação).

    Sem estado de execução persistente (sem `_abort_event`, sem
    `_active_reporter`) — a feature de revisão é somente leitura e não
    oferece cancelamento nesta sprint.
    """

    def __init__(
        self,
        window_provider: Callable[[], webview.Window],
        parser: PlaylistParser,
    ) -> None:
        self._window_provider = window_provider
        self._parser = parser

    def start_review(self, form_data: dict) -> None:
        """Inicia uma execução de `ReviewPlaylistUseCase` em thread dedicada.

        `form_data` é o dicionário coletado pelo JS, com chaves `yaml_path`
        e `output_dir`. Faz uma validação rápida de presença via
        `_validate_form_data` antes de iniciar a thread — feedback visual
        imediato sem alterar a lógica autoritativa do use case.

        NUNCA executa `ReviewPlaylistUseCase.execute(...)` na thread que
        recebeu esta chamada do JS — sempre via
        `threading.Thread(..., daemon=True).start()`.
        """
        error = self._validate_form_data(form_data)
        if error is not None:
            logger.warning("start_review recebeu formulário inválido: %s", error)
            return

        yaml_path = Path(form_data["yaml_path"])
        output_dir = Path(form_data["output_dir"])

        reporter = WebviewReviewReporter(window=self._window_provider())
        use_case = ReviewPlaylistUseCase(parser=self._parser, reporter=reporter)
        options = ReviewPlaylistOptions()

        thread = threading.Thread(
            target=self._run_use_case,
            args=(use_case, yaml_path, output_dir, options, reporter),
            daemon=True,
        )
        thread.start()

    def _validate_form_data(self, form_data: dict) -> str | None:
        """Validação rápida de presença de campos obrigatórios.

        Apenas feedback visual imediato — nunca a fonte de verdade para
        validação de negócio (ver `docs/details/code-patterns.md`).

        Returns:
            Mensagem de erro se algum campo obrigatório estiver ausente,
            `None` se o formulário é válido.
        """
        if not form_data.get("yaml_path"):
            return "yaml_path é obrigatório."
        if not form_data.get("output_dir"):
            return "output_dir é obrigatório."
        return None

    def _run_use_case(
        self,
        use_case: ReviewPlaylistUseCase,
        yaml_path: Path,
        output_dir: Path,
        options: ReviewPlaylistOptions,
        reporter: WebviewReviewReporter,
    ) -> None:
        """Executa o caso de uso na thread dedicada criada por `start_review`.

        Captura `DomainError` levantada durante a execução e a comunica ao
        frontend via `reporter.on_review_error` — nunca deixa a exceção
        matar a thread silenciosamente sem registro.

        Args:
            use_case: Instância de `ReviewPlaylistUseCase` a executar.
            yaml_path: Caminho para o arquivo YAML de playlist.
            output_dir: Diretório com os arquivos de áudio já baixados.
            options: Opções de revisão (sem campos neste sprint).
            reporter: Reporter para comunicar eventos ao frontend.
        """
        try:
            use_case.execute(yaml_path, output_dir, options)
        except DomainError as error:
            logger.error("Revisão de playlist falhou: %s", error)
            reporter.on_review_error(str(error))
