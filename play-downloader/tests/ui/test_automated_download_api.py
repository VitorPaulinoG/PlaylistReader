"""Testes de `AutomatedDownloadApi` (task-024).

Cobre os 7 métodos expostos ao JS, mockando `AutomatedDownloadUseCase`,
`webview.Window` e `WebviewDownloadReporter` - nenhum teste desta suíte
executa yt-dlp, abre uma janela real ou bloqueia em um `threading.Event`
real além do estritamente necessário para validar o dispatch de thread.

Cenários centrais (ver acceptanceCriteria da task-024 em `agents/tasks.json`):

- `start_download` NUNCA executa `AutomatedDownloadUseCase.execute(...)` na
  thread chamadora - sempre via `threading.Thread(...).start()`;
- `choose_yaml_file`/`choose_output_dir` retornam `None` quando o diálogo
  nativo é cancelado;
- `load_playlist` retorna um dict de erro serializável quando
  `PlaylistParseError` é levantada, nunca deixando a exceção propagar crua;
- `submit_review_response`/`submit_overwrite_decision` desserializam a
  string do JS para o Enum correto antes de delegar ao reporter ativo, e
  toleram valores inválidos sem deixar `ValueError` cru propagar;
- `abort()` seta exatamente o `abort_event` da execução em curso.
"""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.playlist import Playlist
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError
from play_downloader.ui.api.automated_download_api import AutomatedDownloadApi


def _make_api(window: MagicMock | None = None) -> tuple[AutomatedDownloadApi, MagicMock]:
    window = window if window is not None else MagicMock()
    api = AutomatedDownloadApi(
        window_provider=lambda: window,
        parser=MagicMock(),
        downloader=MagicMock(),
        metadata_writer=MagicMock(),
        search_provider=MagicMock(),
        skipped_writer=MagicMock(),
        unresolved_writer=MagicMock(),
        failed_writer=MagicMock(),
    )
    return api, window


# --- choose_yaml_file / choose_output_dir ---


def test_choose_yaml_file_returns_path_when_user_selects_file() -> None:
    api, window = _make_api()
    window.create_file_dialog.return_value = ("/home/user/playlist.yaml",)

    result = api.choose_yaml_file()

    assert result == "/home/user/playlist.yaml"
    window.create_file_dialog.assert_called_once()


def test_choose_yaml_file_returns_none_when_dialog_is_cancelled() -> None:
    api, window = _make_api()
    window.create_file_dialog.return_value = None

    assert api.choose_yaml_file() is None


def test_choose_yaml_file_returns_none_when_dialog_returns_empty_tuple() -> None:
    api, window = _make_api()
    window.create_file_dialog.return_value = ()

    assert api.choose_yaml_file() is None


def test_choose_output_dir_returns_path_when_user_selects_directory() -> None:
    api, window = _make_api()
    window.create_file_dialog.return_value = ("/home/user/Music",)

    result = api.choose_output_dir()

    assert result == "/home/user/Music"


def test_choose_output_dir_returns_none_when_dialog_is_cancelled() -> None:
    api, window = _make_api()
    window.create_file_dialog.return_value = None

    assert api.choose_output_dir() is None


# --- load_playlist ---


def test_load_playlist_returns_serializable_dict_for_valid_yaml() -> None:
    api, _ = _make_api()
    track = Track(title="Song", artists=["Artist"], album="Album", position=1)
    api._parser.parse.return_value = Playlist(
        name="My Playlist", tracks=[track], source_path=Path("/tmp/playlist.yaml")
    )

    result = api.load_playlist("/tmp/playlist.yaml")

    assert result == {
        "name": "My Playlist",
        "tracks": [
            {
                "title": "Song",
                "artists": ["Artist"],
                "album": "Album",
                "position": 1,
            }
        ],
    }


def test_load_playlist_returns_empty_tracks_list_for_empty_playlist() -> None:
    api, _ = _make_api()
    api._parser.parse.return_value = Playlist(
        name="Empty", tracks=[], source_path=Path("/tmp/empty.yaml")
    )

    result = api.load_playlist("/tmp/empty.yaml")

    assert result == {"name": "Empty", "tracks": []}


def test_load_playlist_returns_error_dict_when_parse_error_is_raised() -> None:
    api, _ = _make_api()
    api._parser.parse.side_effect = PlaylistParseError("YAML inválido em 'x.yaml'")

    result = api.load_playlist("x.yaml")

    assert result == {"error": "YAML inválido em 'x.yaml'"}


def test_load_playlist_never_propagates_domain_error_to_caller() -> None:
    api, _ = _make_api()
    api._parser.parse.side_effect = PlaylistParseError("erro qualquer")

    # Não deve levantar - apenas retornar o dict de erro.
    result = api.load_playlist("qualquer.yaml")
    assert "error" in result


# --- start_download ---


def test_start_download_never_calls_use_case_execute_on_calling_thread() -> None:
    """Regra crítica: nunca chamar `execute(...)` síncrono na thread do JS."""
    api, _ = _make_api()
    form_data = {
        "yaml_path": "/tmp/playlist.yaml",
        "output_dir": "/tmp/out",
    }

    with patch(
        "play_downloader.ui.api.automated_download_api.threading.Thread"
    ) as mock_thread_cls:
        mock_thread_instance = MagicMock()
        mock_thread_cls.return_value = mock_thread_instance

        api.start_download(form_data)

        mock_thread_cls.assert_called_once()
        _, kwargs = mock_thread_cls.call_args
        assert kwargs["target"] == api._run_use_case
        assert kwargs["daemon"] is True
        mock_thread_instance.start.assert_called_once()


def test_start_download_does_not_start_thread_when_yaml_path_missing() -> None:
    api, _ = _make_api()
    form_data = {"output_dir": "/tmp/out"}

    with patch(
        "play_downloader.ui.api.automated_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        mock_thread_cls.assert_not_called()


def test_start_download_does_not_start_thread_when_output_dir_missing() -> None:
    api, _ = _make_api()
    form_data = {"yaml_path": "/tmp/playlist.yaml"}

    with patch(
        "play_downloader.ui.api.automated_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        mock_thread_cls.assert_not_called()


def test_start_download_does_not_start_thread_when_options_are_invalid() -> None:
    """review_search=True sem smart_search=True levanta InvalidOptionsError
    (BR-002) em `AutomatedDownloadOptions.__post_init__`."""
    api, _ = _make_api()
    form_data = {
        "yaml_path": "/tmp/playlist.yaml",
        "output_dir": "/tmp/out",
        "smart_search": False,
        "review_search": True,
    }

    with patch(
        "play_downloader.ui.api.automated_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        mock_thread_cls.assert_not_called()


def test_start_download_sets_active_abort_event_and_reporter() -> None:
    api, window = _make_api()
    form_data = {"yaml_path": "/tmp/playlist.yaml", "output_dir": "/tmp/out"}

    with patch("play_downloader.ui.api.automated_download_api.threading.Thread"):
        api.start_download(form_data)

    assert isinstance(api._abort_event, threading.Event)
    assert api._active_reporter is not None


def test_start_download_builds_options_from_form_data() -> None:
    api, _ = _make_api()
    form_data = {
        "yaml_path": "/tmp/playlist.yaml",
        "output_dir": "/tmp/out",
        "overwrite": True,
        "smart_search": True,
        "review_search": True,
        "candidate_count": 5,
        "page_size": 2,
        "page_offset": 1,
    }

    with patch(
        "play_downloader.ui.api.automated_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        _, kwargs = mock_thread_cls.call_args
        options = kwargs["args"][3]
        assert options.overwrite is True
        assert options.smart_search is True
        assert options.review_search is True
        assert options.candidate_count == 5
        assert options.page_size == 2
        assert options.page_offset == 1


def test_run_use_case_executes_use_case_with_given_arguments() -> None:
    """`_run_use_case` (executado pela thread dedicada) chama `execute`."""
    api, _ = _make_api()
    use_case = MagicMock()
    yaml_path = Path("/tmp/playlist.yaml")
    output_dir = Path("/tmp/out")
    options = MagicMock()

    api._run_use_case(use_case, yaml_path, output_dir, options)

    use_case.execute.assert_called_once_with(yaml_path, output_dir, options)


def test_run_use_case_swallows_domain_error_without_propagating() -> None:
    """`DomainError` levantado na thread dedicada é capturado na borda,
    nunca propaga para fora de `_run_use_case` (logado, não silenciado)."""
    api, _ = _make_api()
    use_case = MagicMock()
    use_case.execute.side_effect = DownloadError("falha de rede simulada")

    # Não deve levantar.
    api._run_use_case(use_case, Path("/tmp/p.yaml"), Path("/tmp/out"), MagicMock())


# --- abort ---


def test_abort_sets_the_abort_event_of_the_running_execution() -> None:
    api, _ = _make_api()
    form_data = {"yaml_path": "/tmp/playlist.yaml", "output_dir": "/tmp/out"}

    with patch("play_downloader.ui.api.automated_download_api.threading.Thread"):
        api.start_download(form_data)

    abort_event = api._abort_event
    assert abort_event is not None
    assert not abort_event.is_set()

    api.abort()

    assert abort_event.is_set()


def test_abort_is_noop_when_no_execution_is_running() -> None:
    api, _ = _make_api()

    # Não deve levantar mesmo sem nenhuma execução iniciada.
    api.abort()
    assert api._abort_event is None


# --- submit_review_response ---


def test_submit_review_response_deserializes_download_action() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_review_response("download")

    api._active_reporter.submit_review_response.assert_called_once_with(
        ReviewAction.DOWNLOAD
    )


def test_submit_review_response_deserializes_next_action() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_review_response("next")

    api._active_reporter.submit_review_response.assert_called_once_with(
        ReviewAction.NEXT
    )


def test_submit_review_response_deserializes_skip_action() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_review_response("skip")

    api._active_reporter.submit_review_response.assert_called_once_with(
        ReviewAction.SKIP
    )


def test_submit_review_response_is_noop_when_no_active_reporter() -> None:
    api, _ = _make_api()

    # Não deve levantar mesmo sem reporter ativo.
    api.submit_review_response("download")


def test_submit_review_response_with_invalid_value_does_not_raise() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    # Não deve propagar ValueError cru.
    api.submit_review_response("not-a-valid-action")

    api._active_reporter.submit_review_response.assert_not_called()


# --- submit_overwrite_decision ---


def test_submit_overwrite_decision_deserializes_replace_decision() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_overwrite_decision("replace")

    api._active_reporter.submit_overwrite_decision.assert_called_once_with(
        OverwriteDecision.REPLACE
    )


def test_submit_overwrite_decision_deserializes_skip_decision() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_overwrite_decision("skip")

    api._active_reporter.submit_overwrite_decision.assert_called_once_with(
        OverwriteDecision.SKIP
    )


def test_submit_overwrite_decision_deserializes_replace_always_decision() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_overwrite_decision("replace_always")

    api._active_reporter.submit_overwrite_decision.assert_called_once_with(
        OverwriteDecision.REPLACE_ALWAYS
    )


def test_submit_overwrite_decision_is_noop_when_no_active_reporter() -> None:
    api, _ = _make_api()

    # Não deve levantar mesmo sem reporter ativo.
    api.submit_overwrite_decision("replace")


def test_submit_overwrite_decision_with_invalid_value_does_not_raise() -> None:
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_overwrite_decision("not-a-valid-decision")

    api._active_reporter.submit_overwrite_decision.assert_not_called()


# --- integração leve start_download -> WebviewDownloadReporter real ---


def test_start_download_instantiates_webview_download_reporter_with_window_and_abort_event() -> (
    None
):
    api, window = _make_api()
    form_data = {"yaml_path": "/tmp/playlist.yaml", "output_dir": "/tmp/out"}

    with (
        patch("play_downloader.ui.api.automated_download_api.threading.Thread"),
        patch(
            "play_downloader.ui.api.automated_download_api.WebviewDownloadReporter"
        ) as mock_reporter_cls,
    ):
        api.start_download(form_data)

        mock_reporter_cls.assert_called_once_with(
            window=window, abort_event=api._abort_event
        )
