"""`AutomatedDownloadApi` - bridge JS↔Python exposta via `js_api=` ao pywebview.

Único ponto de entrada JS→Python desta sprint (Fase 6 de `agents/plan.md`,
task-024). Expõe 7 métodos chamados por `pywebview.api.<metodo>(...)` a
partir de `ui/web/js/automated-download.js` (Fase 7, fora deste escopo):
`choose_yaml_file`, `choose_output_dir`, `load_playlist`, `start_download`,
`abort`, `submit_review_response`, `submit_overwrite_decision`.

Réplica do papel de `DownloadController`
(`playlist-downloader-ui/playlist_downloader_ui/controllers/download_controller.py`,
legado Qt) adaptada ao transporte pywebview: onde o Controller legado conecta
Signals e devolve um `DownloadWorker` para a View iniciar, esta classe monta
e inicia a `threading.Thread` ela mesma (não há um loop de eventos Qt
disponível aqui para repassar a responsabilidade).

Regra crítica (`docs/details/forbidden-patterns.md`, "bloquear a thread
principal do pywebview"): `start_download` NUNCA executa
`AutomatedDownloadUseCase.execute(...)` na thread que recebeu a chamada do
JS - sempre via `threading.Thread(..., daemon=True).start()`.

Regra crítica (`docs/details/forbidden-patterns.md`, "lógica de negócio nas
classes Api"): esta classe apenas traduz a chamada do JS para o caso de uso
correspondente e o resultado de volta - nenhuma regra de negócio (validação
autoritativa, paginação, heurística de score, decisão de overwrite) vive
aqui. A validação de formulário feita em `_validate_form_data` é
deliberadamente "rápida" (apenas feedback visual imediato, replicando
`DownloadController.validate` do legado) - a validação autoritativa
permanece em `AutomatedDownloadOptions.__post_init__` (Backend, DA-04); se
ambas divergirem, a autoritativa sempre prevalece.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Callable

import webview

from play_downloader.application.automated_download.automated_download_options import (
    AutomatedDownloadOptions,
)
from play_downloader.application.automated_download.automated_download_use_case import (
    AutomatedDownloadUseCase,
)
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError
from play_downloader.ui.api.webview_download_reporter import WebviewDownloadReporter

if TYPE_CHECKING:
    from play_downloader.domain.ports.download_reporter import DownloadReporter
    from play_downloader.domain.ports.metadata_writer import MetadataWriter
    from play_downloader.domain.ports.playlist_parser import PlaylistParser
    from play_downloader.domain.ports.search_provider import SearchProvider
    from play_downloader.domain.ports.track_downloader import TrackDownloader
    from play_downloader.infrastructure.writers.failed_tracks_writer import (
        FailedTracksWriter,
    )
    from play_downloader.infrastructure.writers.skipped_tracks_writer import (
        SkippedTracksWriter,
    )
    from play_downloader.infrastructure.writers.unresolved_tracks_writer import (
        UnresolvedTracksWriter,
    )

logger = logging.getLogger(__name__)

#: Diálogo nativo de seleção de arquivo - restrito a YAML (`choose_yaml_file`).
_YAML_FILE_TYPES = ("YAML Files (*.yaml;*.yml)",)


class AutomatedDownloadApi:
    """Classe `Api` exposta ao JS para o modo Download Automatizado.

    Recebe via construtor um `window_provider` (closure que retorna a
    `webview.Window` ativa, já que a janela só existe depois de
    `webview.create_window(...)` ser chamado em `webview_app.py`) e os
    adapters reais de Infrastructure (DI manual, nunca instanciados aqui -
    ver `docs/details/code-patterns.md`, "Injeção de Dependência").

    Mantém uma referência à "execução em curso" (`_abort_event`/
    `_active_reporter`, análogo a `DownloadController.active_reporter` no
    legado Qt) para que `abort()`/`submit_review_response()`/
    `submit_overwrite_decision()` consigam localizá-la - apenas 1 execução
    por vez nesta sprint (sem fila/concorrência de múltiplos downloads
    simultâneos).
    """

    def __init__(
        self,
        window_provider: Callable[[], webview.Window],
        parser: PlaylistParser,
        downloader: TrackDownloader,
        metadata_writer: MetadataWriter,
        search_provider: SearchProvider,
        skipped_writer: SkippedTracksWriter | None = None,
        unresolved_writer: UnresolvedTracksWriter | None = None,
        failed_writer: FailedTracksWriter | None = None,
    ) -> None:
        self._window_provider = window_provider
        self._parser = parser
        self._downloader = downloader
        self._metadata_writer = metadata_writer
        self._search_provider = search_provider
        self._skipped_writer = skipped_writer
        self._unresolved_writer = unresolved_writer
        self._failed_writer = failed_writer

        self._abort_event: threading.Event | None = None
        self._active_reporter: WebviewDownloadReporter | None = None

    # --- Seleção de arquivos (diálogos nativos do pywebview) ---

    def choose_yaml_file(self) -> str | None:
        """Abre o diálogo nativo de seleção de arquivo YAML.

        Retorna `None` quando o usuário cancela o diálogo (replicando o
        comportamento de `create_file_dialog`, que retorna `None`/tupla
        vazia nesse caso).
        """
        result = self._window_provider().create_file_dialog(
            webview.FileDialog.OPEN, file_types=_YAML_FILE_TYPES
        )
        return self._first_selected_path(result)

    def choose_output_dir(self) -> str | None:
        """Abre o diálogo nativo de seleção de diretório de destino.

        Retorna `None` quando o usuário cancela o diálogo.
        """
        result = self._window_provider().create_file_dialog(webview.FileDialog.FOLDER)
        return self._first_selected_path(result)

    @staticmethod
    def _first_selected_path(result: object) -> str | None:
        """Normaliza o retorno de `create_file_dialog` para `str | None`.

        `create_file_dialog` pode retornar `None`, uma tupla vazia (cancelado)
        ou uma tupla/lista com 1+ caminhos selecionados, dependendo da
        plataforma/versão do pywebview - esta classe nunca decide regra de
        negócio aqui, apenas normaliza o formato de retorno para o JS.
        """
        if not result:
            return None
        return str(result[0])

    # --- Visualização da playlist (painel C) - nunca inicia download ---

    def load_playlist(self, yaml_path: str) -> dict:
        """Carrega e traduz a playlist do YAML em `yaml_path` para um dict.

        Usa o `PlaylistParser` real (injetado via construtor) apenas para
        visualização (painel C) - NUNCA chama o caso de uso de download.
        Captura `PlaylistParseError` e retorna um dict de erro serializável
        (`{'error': mensagem}`) em vez de deixar a exceção propagar crua
        para o JS (borda externa captura `DomainError`, ver
        `docs/details/code-patterns.md`).
        """
        try:
            playlist = self._parser.parse(Path(yaml_path))
        except PlaylistParseError as error:
            logger.info("Falha ao carregar playlist '%s': %s", yaml_path, error)
            return {"error": str(error)}

        return {
            "name": playlist.name,
            "tracks": [
                {
                    "title": track.title,
                    "artists": list(track.artists),
                    "album": track.album,
                    "position": track.position,
                }
                for track in playlist.tracks
            ],
        }

    # --- Disparo/controle da execução de download ---

    def start_download(self, form_data: dict) -> None:
        """Inicia uma execução de `AutomatedDownloadUseCase` em thread dedicada.

        `form_data` é o dicionário coletado pelo JS (painel B/C/D), com
        chaves correspondendo aos campos esperados (`yaml_path`,
        `output_dir`, mais os campos de `AutomatedDownloadOptions`). Faz
        apenas uma validação "rápida" de presença (`_validate_form_data`)
        para feedback visual imediato - a validação autoritativa é sempre
        `AutomatedDownloadOptions.__post_init__` (Backend, DA-04).

        NUNCA executa `AutomatedDownloadUseCase.execute(...)` na thread que
        recebeu esta chamada do JS - sempre via
        `threading.Thread(..., daemon=True).start()` (ver
        `docs/details/forbidden-patterns.md`, "bloquear a thread principal
        do pywebview").
        """
        error = self._validate_form_data(form_data)
        if error is not None:
            logger.warning("start_download recebeu formulário inválido: %s", error)
            return

        yaml_path = Path(form_data["yaml_path"])
        output_dir = Path(form_data["output_dir"])

        try:
            options = self._build_options(form_data)
        except DomainError as domain_error:
            logger.warning(
                "start_download: AutomatedDownloadOptions inválido: %s", domain_error
            )
            return

        abort_event = threading.Event()
        reporter = WebviewDownloadReporter(
            window=self._window_provider(), abort_event=abort_event
        )
        self._abort_event = abort_event
        self._active_reporter = reporter

        use_case = AutomatedDownloadUseCase(
            parser=self._parser,
            downloader=self._downloader,
            metadata_writer=self._metadata_writer,
            search_provider=self._search_provider,
            reporter=reporter,
            skipped_writer=self._skipped_writer,
            unresolved_writer=self._unresolved_writer,
            failed_writer=self._failed_writer,
        )

        thread = threading.Thread(
            target=self._run_use_case,
            args=(use_case, yaml_path, output_dir, options),
            daemon=True,
        )
        thread.start()

    def _run_use_case(
        self,
        use_case: AutomatedDownloadUseCase,
        yaml_path: Path,
        output_dir: Path,
        options: AutomatedDownloadOptions,
    ) -> None:
        """Executa o caso de uso na thread dedicada criada por `start_download`.

        Qualquer `DomainError` levantada durante a execução é capturada
        aqui (a borda externa, ver `docs/details/code-patterns.md`) e
        apenas logada - nunca deixa a exceção matar a thread silenciosamente
        sem registro. `KeyboardInterrupt` (abort cooperativo) já é tratado
        internamente por `AutomatedDownloadUseCase.execute`, então não
        precisa de tratamento adicional aqui.
        """
        try:
            use_case.execute(yaml_path, output_dir, options)
        except DomainError as domain_error:
            logger.error(
                "Execução de Download Automatizado falhou: %s", domain_error
            )

    @staticmethod
    def _validate_form_data(form_data: dict) -> str | None:
        """Validação rápida de presença de campos obrigatórios.

        Réplica, em escopo mínimo, de `DownloadController.validate` (legado)
        - apenas feedback visual imediato, nunca a fonte de verdade (ver
        `docs/details/code-patterns.md`, "Validação de Input").
        """
        if not form_data.get("yaml_path"):
            return "yaml_path é obrigatório."
        if not form_data.get("output_dir"):
            return "output_dir é obrigatório."
        return None

    @staticmethod
    def _build_options(form_data: dict) -> AutomatedDownloadOptions:
        """Constrói `AutomatedDownloadOptions` a partir do `form_data` bruto.

        Apenas tradução de tipos (dict → dataclass) - a validação
        autoritativa ocorre em `AutomatedDownloadOptions.__post_init__`.
        """
        return AutomatedDownloadOptions(
            overwrite=bool(form_data.get("overwrite", False)),
            smart_search=bool(form_data.get("smart_search", False)),
            review_search=bool(form_data.get("review_search", False)),
            candidate_count=int(form_data.get("candidate_count", 10)),
            page_size=form_data.get("page_size"),
            page_offset=int(form_data.get("page_offset", 0)),
        )

    @property
    def active_reporter(self) -> WebviewDownloadReporter | None:
        """Retorna o `WebviewDownloadReporter` da execução ativa, ou `None`.

        Permite que `AppApi` roteie `submit_review_response` /
        `submit_overwrite_decision` para o sub-api com reporter ativo,
        sem expor o atributo interno diretamente.
        """
        return self._active_reporter

    def abort(self) -> None:
        """Sinaliza abort cooperativo para a execução em curso.

        Seta exatamente o `abort_event` da execução em curso (nunca um
        Event genérico desconectado dela) - sem efeito caso nenhuma
        execução tenha sido iniciada ainda.
        """
        if self._abort_event is not None:
            self._abort_event.set()

    # --- Respostas do usuário aos callbacks bloqueantes do Reporter ---

    def submit_review_response(self, action: str) -> None:
        """Desserializa `action` para `ReviewAction` e libera `review_candidate`.

        Delega ao `WebviewDownloadReporter` ativo. Uma string fora dos
        valores válidos do Enum é tratada sem deixar `ValueError` cru
        propagar para o JS - apenas logada.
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

        Delega ao `WebviewDownloadReporter` ativo. Uma string fora dos
        valores válidos do Enum é tratada sem deixar `ValueError` cru
        propagar para o JS - apenas logada.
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
