"""Testes de `ReviewPlaylistApi` e `WebviewReviewReporter` (task-003).

Cobre os métodos expostos ao JS (`start_review`) e os três métodos de
`WebviewReviewReporter` (`on_review_started`, `on_review_finished`,
`on_review_error`), mockando `webview.Window` para interceptar
`evaluate_js` — nenhum teste abre janela real, executa yt-dlp ou bloqueia
em `threading.Event`.

Cenários centrais (ver acceptanceCriteria da task-003 em `agents/tasks.json`):

- `start_review` com form_data válido inicia `threading.Thread(daemon=True)`;
- `start_review` sem `yaml_path` → sem thread, loga warning;
- `start_review` sem `output_dir` → sem thread, loga warning;
- `_run_use_case` com use case que levanta `DomainError` → chama
  `reporter.on_review_error` com a mensagem, sem re-levantar;
- `_run_use_case` com use case que conclui com sucesso → `on_review_error`
  NÃO é chamado;
- `WebviewReviewReporter.on_review_started` → `evaluate_js` chamado com
  payload `playDownloader:reviewStarted`;
- `WebviewReviewReporter.on_review_finished` → `evaluate_js` chamado com
  payload `playDownloader:reviewFinished` contendo `missingTracks` como lista;
- `WebviewReviewReporter.on_review_error` → `evaluate_js` chamado com
  payload `playDownloader:reviewError`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from unittest.mock import MagicMock, patch

from play_downloader.application.review_playlist.playlist_review_summary import (
    PlaylistReviewSummary,
)
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.ui.api.review_playlist_api import ReviewPlaylistApi
from play_downloader.ui.api.webview_review_reporter import WebviewReviewReporter


# ---------------------------------------------------------------------------
# Fakes para isolamento
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class FakeReviewReporter:
    """Fake de `ReviewReporter` para testes de `_run_use_case`.

    Registra todas as chamadas nos atributos de lista, sem dispatchar
    eventos reais via `evaluate_js`.
    """

    started_calls: list[tuple[str, int]] = field(default_factory=list)
    finished_calls: list[PlaylistReviewSummary] = field(default_factory=list)
    error_calls: list[str] = field(default_factory=list)

    def on_review_started(self, playlist_name: str, total_tracks: int) -> None:
        self.started_calls.append((playlist_name, total_tracks))

    def on_review_finished(self, summary: PlaylistReviewSummary) -> None:
        self.finished_calls.append(summary)

    def on_review_error(self, message: str) -> None:
        self.error_calls.append(message)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_api(window: MagicMock | None = None) -> tuple[ReviewPlaylistApi, MagicMock]:
    """Cria um `ReviewPlaylistApi` com todas as dependências mockadas.

    Retorna a tupla (api, window_mock) para que os testes possam inspecionar
    chamadas no window quando necessário.
    """
    window = window if window is not None else MagicMock()
    api = ReviewPlaylistApi(
        window_provider=lambda: window,
        parser=MagicMock(),
    )
    return api, window


def _extract_event_name_and_detail(evaluate_js_call: str) -> tuple[str, dict]:
    """Extrai o nome do evento e o detail do payload de uma chamada `evaluate_js`.

    Espera o formato:
        document.dispatchEvent(new CustomEvent('playDownloader:<name>', { detail: <json> }))
    """
    call_str = evaluate_js_call
    # Extrair o nome do evento
    start = call_str.index("'playDownloader:") + len("'playDownloader:")
    end = call_str.index("'", start)
    event_name = call_str[start:end]
    # Extrair o JSON do detail
    detail_start = call_str.index("detail: ") + len("detail: ")
    detail_end = call_str.rindex("})")
    detail_json = call_str[detail_start:detail_end]
    detail = json.loads(detail_json)
    return event_name, detail


# ---------------------------------------------------------------------------
# ReviewPlaylistApi — start_review validação
# ---------------------------------------------------------------------------


def test_start_review_missing_yaml_path_does_not_spawn_thread() -> None:
    """sem 'yaml_path' em form_data -> thread não iniciada, sem exceção."""
    api, _ = _make_api()
    form_data = {"output_dir": "/tmp/music"}

    with patch(
        "play_downloader.ui.api.review_playlist_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_review(form_data)

        mock_thread_cls.assert_not_called()


def test_start_review_missing_output_dir_does_not_spawn_thread() -> None:
    """sem 'output_dir' em form_data -> thread não iniciada, sem exceção."""
    api, _ = _make_api()
    form_data = {"yaml_path": "/tmp/playlist.yaml"}

    with patch(
        "play_downloader.ui.api.review_playlist_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_review(form_data)

        mock_thread_cls.assert_not_called()


def test_start_review_missing_yaml_path_logs_warning() -> None:
    """sem 'yaml_path' em form_data -> warning logado."""
    api, _ = _make_api()
    form_data = {"output_dir": "/tmp/music"}

    with patch("play_downloader.ui.api.review_playlist_api.logger") as mock_logger:
        api.start_review(form_data)
        mock_logger.warning.assert_called_once()


def test_start_review_missing_output_dir_logs_warning() -> None:
    """sem 'output_dir' em form_data -> warning logado."""
    api, _ = _make_api()
    form_data = {"yaml_path": "/tmp/playlist.yaml"}

    with patch("play_downloader.ui.api.review_playlist_api.logger") as mock_logger:
        api.start_review(form_data)
        mock_logger.warning.assert_called_once()


# ---------------------------------------------------------------------------
# ReviewPlaylistApi — start_review thread daemon
# ---------------------------------------------------------------------------


def test_start_review_valid_form_spawns_daemon_thread() -> None:
    """start_review com form_data válido inicia uma thread daemon."""
    api, _ = _make_api()
    form_data = {"yaml_path": "/tmp/playlist.yaml", "output_dir": "/tmp/music"}

    with patch(
        "play_downloader.ui.api.review_playlist_api.threading.Thread"
    ) as mock_thread_cls:
        mock_thread_instance = MagicMock()
        mock_thread_cls.return_value = mock_thread_instance

        api.start_review(form_data)

        mock_thread_cls.assert_called_once()
        _, kwargs = mock_thread_cls.call_args
        assert kwargs["target"] == api._run_use_case
        assert kwargs["daemon"] is True
        mock_thread_instance.start.assert_called_once()


def test_start_review_valid_form_args_contain_correct_paths() -> None:
    """Os args da thread contêm os Paths corretos extraídos do form_data."""
    api, _ = _make_api()
    form_data = {
        "yaml_path": "/tmp/playlist.yaml",
        "output_dir": "/tmp/music",
    }

    with patch(
        "play_downloader.ui.api.review_playlist_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_review(form_data)

        _, kwargs = mock_thread_cls.call_args
        args = kwargs["args"]
        # args[0] = use_case, args[1] = yaml_path, args[2] = output_dir,
        # args[3] = options, args[4] = reporter
        yaml_path_arg = args[1]
        output_dir_arg = args[2]

    assert yaml_path_arg == Path("/tmp/playlist.yaml")
    assert output_dir_arg == Path("/tmp/music")


# ---------------------------------------------------------------------------
# ReviewPlaylistApi — _run_use_case
# ---------------------------------------------------------------------------


def test_run_use_case_calls_execute_with_correct_arguments() -> None:
    """_run_use_case chama use_case.execute com os argumentos corretos."""
    api, _ = _make_api()
    use_case = MagicMock()
    reporter = FakeReviewReporter()
    yaml_path = Path("/tmp/playlist.yaml")
    output_dir = Path("/tmp/music")
    options = MagicMock()

    api._run_use_case(use_case, yaml_path, output_dir, options, reporter)

    use_case.execute.assert_called_once_with(yaml_path, output_dir, options)


def test_run_use_case_domain_error_calls_reporter_on_review_error() -> None:
    """`DomainError` levantado em execute -> `reporter.on_review_error` chamado com a mensagem."""
    api, _ = _make_api()
    use_case = MagicMock()
    use_case.execute.side_effect = DomainError("diretório não encontrado")
    reporter = FakeReviewReporter()

    api._run_use_case(
        use_case, Path("/tmp/playlist.yaml"), Path("/tmp/music"), MagicMock(), reporter
    )

    assert len(reporter.error_calls) == 1
    assert "diretório não encontrado" in reporter.error_calls[0]


def test_run_use_case_domain_error_does_not_propagate() -> None:
    """`DomainError` é capturado — não propaga para fora de `_run_use_case`."""
    api, _ = _make_api()
    use_case = MagicMock()
    use_case.execute.side_effect = DomainError("erro simulado")
    reporter = FakeReviewReporter()

    # Não deve levantar exceção.
    api._run_use_case(
        use_case, Path("/tmp/playlist.yaml"), Path("/tmp/music"), MagicMock(), reporter
    )


def test_run_use_case_success_does_not_call_on_review_error() -> None:
    """Execução bem-sucedida -> `on_review_error` NÃO é chamado."""
    api, _ = _make_api()
    use_case = MagicMock()
    use_case.execute.return_value = MagicMock()  # sucesso — retorna summary
    reporter = FakeReviewReporter()

    api._run_use_case(
        use_case, Path("/tmp/playlist.yaml"), Path("/tmp/music"), MagicMock(), reporter
    )

    assert reporter.error_calls == []


def test_run_use_case_success_does_not_call_on_review_started_or_finished() -> None:
    """_run_use_case não chama diretamente on_review_started nem on_review_finished.

    Essas chamadas são responsabilidade do use case — _run_use_case apenas
    chama execute() e captura DomainError.
    """
    api, _ = _make_api()
    use_case = MagicMock()
    reporter = FakeReviewReporter()

    api._run_use_case(
        use_case, Path("/tmp/playlist.yaml"), Path("/tmp/music"), MagicMock(), reporter
    )

    assert reporter.started_calls == []
    assert reporter.finished_calls == []


# ---------------------------------------------------------------------------
# WebviewReviewReporter — on_review_started
# ---------------------------------------------------------------------------


def test_on_review_started_dispatches_correct_event() -> None:
    """`on_review_started` chama `evaluate_js` com evento `playDownloader:reviewStarted`."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    reporter.on_review_started("My Playlist", 10)

    window.evaluate_js.assert_called_once()
    call_str = window.evaluate_js.call_args[0][0]
    assert "playDownloader:reviewStarted" in call_str


def test_on_review_started_payload_contains_playlist_name_and_total_tracks() -> None:
    """`on_review_started` payload contém `playlistName` e `totalTracks` corretos."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    reporter.on_review_started("My Playlist", 42)

    call_str = window.evaluate_js.call_args[0][0]
    event_name, detail = _extract_event_name_and_detail(call_str)

    assert event_name == "reviewStarted"
    assert detail["playlistName"] == "My Playlist"
    assert detail["totalTracks"] == 42


# ---------------------------------------------------------------------------
# WebviewReviewReporter — on_review_finished
# ---------------------------------------------------------------------------


def test_on_review_finished_dispatches_correct_event() -> None:
    """`on_review_finished` chama `evaluate_js` com evento `playDownloader:reviewFinished`."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    summary = PlaylistReviewSummary(
        playlist_name="My Playlist",
        total_tracks=5,
        missing_tracks=[],
    )

    reporter.on_review_finished(summary)

    window.evaluate_js.assert_called_once()
    call_str = window.evaluate_js.call_args[0][0]
    assert "playDownloader:reviewFinished" in call_str


def test_on_review_finished_payload_contains_all_fields() -> None:
    """`on_review_finished` payload contém todos os campos esperados."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    track = Track(title="Bohemian Rhapsody", artists=["Queen"], position=1)
    summary = PlaylistReviewSummary(
        playlist_name="Rock Classics",
        total_tracks=10,
        missing_tracks=[track],
    )

    reporter.on_review_finished(summary)

    call_str = window.evaluate_js.call_args[0][0]
    event_name, detail = _extract_event_name_and_detail(call_str)

    assert event_name == "reviewFinished"
    assert detail["playlistName"] == "Rock Classics"
    assert detail["totalTracks"] == 10
    assert detail["missingCount"] == 1
    assert detail["foundCount"] == 9


def test_on_review_finished_missing_tracks_is_list() -> None:
    """`on_review_finished` `missingTracks` é serializada como lista."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    track = Track(title="Bohemian Rhapsody", artists=["Queen"], position=1)
    summary = PlaylistReviewSummary(
        playlist_name="My Playlist",
        total_tracks=5,
        missing_tracks=[track],
    )

    reporter.on_review_finished(summary)

    call_str = window.evaluate_js.call_args[0][0]
    _, detail = _extract_event_name_and_detail(call_str)

    assert isinstance(detail["missingTracks"], list)
    assert len(detail["missingTracks"]) == 1


def test_on_review_finished_missing_track_structure() -> None:
    """`missingTracks[0]` contém `title`, `artists` (lista) e `position`."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    track = Track(title="Bohemian Rhapsody", artists=["Queen", "Mercury"], position=1)
    summary = PlaylistReviewSummary(
        playlist_name="My Playlist",
        total_tracks=5,
        missing_tracks=[track],
    )

    reporter.on_review_finished(summary)

    call_str = window.evaluate_js.call_args[0][0]
    _, detail = _extract_event_name_and_detail(call_str)

    first = detail["missingTracks"][0]
    assert first["title"] == "Bohemian Rhapsody"
    assert first["artists"] == ["Queen", "Mercury"]
    assert first["position"] == 1


def test_on_review_finished_missing_track_position_none() -> None:
    """`position=None` é serializado como `null` em JSON (None em Python após parse)."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    track = Track(title="Some Song", artists=[], position=None)
    summary = PlaylistReviewSummary(
        playlist_name="My Playlist",
        total_tracks=1,
        missing_tracks=[track],
    )

    reporter.on_review_finished(summary)

    call_str = window.evaluate_js.call_args[0][0]
    _, detail = _extract_event_name_and_detail(call_str)

    assert detail["missingTracks"][0]["position"] is None


def test_on_review_finished_empty_missing_tracks() -> None:
    """`missingTracks=[]` quando nenhuma faixa está faltando."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    summary = PlaylistReviewSummary(
        playlist_name="My Playlist",
        total_tracks=5,
        missing_tracks=[],
    )

    reporter.on_review_finished(summary)

    call_str = window.evaluate_js.call_args[0][0]
    _, detail = _extract_event_name_and_detail(call_str)

    assert detail["missingTracks"] == []
    assert detail["missingCount"] == 0
    assert detail["foundCount"] == 5


# ---------------------------------------------------------------------------
# WebviewReviewReporter — on_review_error
# ---------------------------------------------------------------------------


def test_on_review_error_dispatches_correct_event() -> None:
    """`on_review_error` chama `evaluate_js` com evento `playDownloader:reviewError`."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    reporter.on_review_error("YAML inválido")

    window.evaluate_js.assert_called_once()
    call_str = window.evaluate_js.call_args[0][0]
    assert "playDownloader:reviewError" in call_str


def test_on_review_error_payload_contains_message() -> None:
    """`on_review_error` payload contém o campo `message` com a mensagem correta."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    reporter.on_review_error("Diretório inexistente: /tmp/nada")

    call_str = window.evaluate_js.call_args[0][0]
    event_name, detail = _extract_event_name_and_detail(call_str)

    assert event_name == "reviewError"
    assert detail["message"] == "Diretório inexistente: /tmp/nada"


# ---------------------------------------------------------------------------
# WebviewReviewReporter — ausência de threading.Event
# ---------------------------------------------------------------------------


def test_webview_review_reporter_has_no_abort_event() -> None:
    """`WebviewReviewReporter` não expõe atributo de abort (ausência intencional)."""
    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    assert not hasattr(reporter, "_abort_event")
    assert not hasattr(reporter, "abort_event")


def test_webview_review_reporter_has_no_threading_events() -> None:
    """`WebviewReviewReporter` não cria threading.Event internamente."""
    import threading

    window = MagicMock()
    reporter = WebviewReviewReporter(window=window)

    # Verificar que nenhum atributo interno é uma threading.Event
    for attr_name in vars(reporter):
        attr_value = getattr(reporter, attr_name)
        assert not isinstance(attr_value, threading.Event), (
            f"Atributo '{attr_name}' é threading.Event — ausente intencionalmente"
        )
