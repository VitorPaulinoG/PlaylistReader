"""Testes de `ManualDownloadApi` (task-006).

Cobre os métodos expostos ao JS (start_download, abort,
submit_review_response, submit_overwrite_decision) e a property
active_reporter, mockando webview.Window, downloader, metadata_writer e
search_provider - nenhum teste executa yt-dlp, abre janela real ou
bloqueia em threading.Event real.

Cenários centrais (ver acceptanceCriteria da task-006 em `agents/tasks.json`):

- `start_download` NUNCA executa `ManualDownloadUseCase.execute(...)` na
  thread chamadora - sempre via `threading.Thread(..., daemon=True).start()`;
- form_data incompleto (sem title ou output_dir) -> thread não iniciada;
- Track construído a partir de form_data: album='', source_url='' e
  position ausente são convertidos para None;
- `abort()` seta exatamente o abort_event da execução em curso;
- `submit_review_response` / `submit_overwrite_decision` desserializam a
  string do JS para o Enum correto antes de delegar ao reporter ativo, e
  toleram valores inválidos sem deixar ValueError cru propagar;
- `active_reporter` retorna None antes de qualquer start_download.
"""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.ui.api.manual_download_api import ManualDownloadApi


def _make_api(window: MagicMock | None = None) -> tuple[ManualDownloadApi, MagicMock]:
    """Cria um `ManualDownloadApi` com todas as dependências mockadas.

    Retorna a tupla (api, window_mock) para que os testes possam inspecionar
    chamadas no window quando necessário.
    """
    window = window if window is not None else MagicMock()
    api = ManualDownloadApi(
        window_provider=lambda: window,
        downloader=MagicMock(),
        metadata_writer=MagicMock(),
        search_provider=MagicMock(),
    )
    return api, window


# ---------------------------------------------------------------------------
# active_reporter
# ---------------------------------------------------------------------------


def test_active_reporter_is_none_before_start() -> None:
    """active_reporter retorna None antes de qualquer start_download."""
    api, _ = _make_api()

    assert api.active_reporter is None


# ---------------------------------------------------------------------------
# start_download — verificação de thread
# ---------------------------------------------------------------------------


def test_start_download_spawns_thread() -> None:
    """start_download com form_data válido NÃO chama use_case.execute() na thread de teste.

    Verifica que threading.Thread foi criada com daemon=True e target correto,
    e que thread.start() foi chamado exatamente uma vez.
    """
    api, _ = _make_api()
    form_data = {
        "title": "Bohemian Rhapsody",
        "artists": ["Queen"],
        "output_dir": "/tmp/music",
    }

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        mock_thread_instance = MagicMock()
        mock_thread_cls.return_value = mock_thread_instance

        api.start_download(form_data)

        mock_thread_cls.assert_called_once()
        _, kwargs = mock_thread_cls.call_args
        assert kwargs["target"] == api._run_use_case
        assert kwargs["daemon"] is True
        mock_thread_instance.start.assert_called_once()


def test_start_download_missing_title() -> None:
    """sem 'title' em form_data -> sem thread iniciada."""
    api, _ = _make_api()
    form_data = {"output_dir": "/tmp/music"}

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        mock_thread_cls.assert_not_called()


def test_start_download_missing_output_dir() -> None:
    """sem 'output_dir' em form_data -> sem thread iniciada."""
    api, _ = _make_api()
    form_data = {"title": "Bohemian Rhapsody", "artists": ["Queen"]}

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        mock_thread_cls.assert_not_called()


def test_start_download_invalid_options_no_thread() -> None:
    """review_search=True sem smart_search=True levanta InvalidOptionsError (BR-002) ->
    DomainError capturado, sem thread iniciada."""
    api, _ = _make_api()
    form_data = {
        "title": "Bohemian Rhapsody",
        "artists": ["Queen"],
        "output_dir": "/tmp/music",
        "smart_search": False,
        "review_search": True,
    }

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        mock_thread_cls.assert_not_called()


# ---------------------------------------------------------------------------
# Track construction — inspeciona os args passados à thread mock
# ---------------------------------------------------------------------------


def test_track_construction_all_fields() -> None:
    """title, artists, album, position e source_url construídos corretamente a partir do form_data."""
    api, _ = _make_api()
    form_data = {
        "title": "Bohemian Rhapsody",
        "artists": ["Queen"],
        "album": "A Night at the Opera",
        "position": 11,
        "source_url": "https://example.com/track",
        "output_dir": "/tmp/music",
    }

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        _, kwargs = mock_thread_cls.call_args
        track = kwargs["args"][1]

    assert track.title == "Bohemian Rhapsody"
    assert list(track.artists) == ["Queen"]
    assert track.album == "A Night at the Opera"
    assert track.position == 11
    assert track.source_url == "https://example.com/track"


def test_track_album_empty_string_becomes_none() -> None:
    """album='' -> track.album is None."""
    api, _ = _make_api()
    form_data = {
        "title": "Bohemian Rhapsody",
        "artists": ["Queen"],
        "album": "",
        "output_dir": "/tmp/music",
    }

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        _, kwargs = mock_thread_cls.call_args
        track = kwargs["args"][1]

    assert track.album is None


def test_track_source_url_empty_string_becomes_none() -> None:
    """source_url='' -> track.source_url is None."""
    api, _ = _make_api()
    form_data = {
        "title": "Bohemian Rhapsody",
        "artists": ["Queen"],
        "source_url": "",
        "output_dir": "/tmp/music",
    }

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        _, kwargs = mock_thread_cls.call_args
        track = kwargs["args"][1]

    assert track.source_url is None


def test_track_position_absent_becomes_none() -> None:
    """position ausente em form_data -> track.position is None."""
    api, _ = _make_api()
    form_data = {
        "title": "Bohemian Rhapsody",
        "artists": ["Queen"],
        "output_dir": "/tmp/music",
    }

    with patch(
        "play_downloader.ui.api.manual_download_api.threading.Thread"
    ) as mock_thread_cls:
        api.start_download(form_data)

        _, kwargs = mock_thread_cls.call_args
        track = kwargs["args"][1]

    assert track.position is None


# ---------------------------------------------------------------------------
# _run_use_case — executado pela thread dedicada
# ---------------------------------------------------------------------------


def test_run_use_case_executes_use_case_with_given_arguments() -> None:
    """_run_use_case chama use_case.execute com os argumentos corretos."""
    from pathlib import Path

    api, _ = _make_api()
    use_case = MagicMock()
    track = MagicMock()
    output_dir = Path("/tmp/music")
    options = MagicMock()

    api._run_use_case(use_case, track, output_dir, options)

    use_case.execute.assert_called_once_with(track, output_dir, options)


def test_run_use_case_swallows_domain_error_without_propagating() -> None:
    """DomainError levantado na thread dedicada é capturado, sem propagar."""
    from pathlib import Path

    from play_downloader.domain.errors.download_error import DownloadError

    api, _ = _make_api()
    use_case = MagicMock()
    use_case.execute.side_effect = DownloadError("falha simulada")

    # Não deve levantar.
    api._run_use_case(use_case, MagicMock(), Path("/tmp/music"), MagicMock())


def test_run_use_case_clears_active_reporter_in_finally() -> None:
    """_active_reporter é limpo no finally independente de sucesso ou erro."""
    from pathlib import Path

    api, _ = _make_api()
    api._active_reporter = MagicMock()

    use_case = MagicMock()
    api._run_use_case(use_case, MagicMock(), Path("/tmp/music"), MagicMock())

    assert api._active_reporter is None


# ---------------------------------------------------------------------------
# abort
# ---------------------------------------------------------------------------


def test_abort_sets_abort_event() -> None:
    """abort() seta o abort_event da execução ativa."""
    api, _ = _make_api()
    form_data = {
        "title": "Bohemian Rhapsody",
        "artists": ["Queen"],
        "output_dir": "/tmp/music",
    }

    with patch("play_downloader.ui.api.manual_download_api.threading.Thread"):
        api.start_download(form_data)

    abort_event = api._abort_event
    assert abort_event is not None
    assert not abort_event.is_set()

    api.abort()

    assert abort_event.is_set()


def test_abort_before_start_no_error() -> None:
    """abort() antes de start_download não levanta exceção."""
    api, _ = _make_api()

    api.abort()  # não deve levantar

    assert api._abort_event is None


# ---------------------------------------------------------------------------
# submit_review_response
# ---------------------------------------------------------------------------


def test_submit_review_response_delegates_to_reporter() -> None:
    """ação válida ('download') delegada ao _active_reporter como ReviewAction.DOWNLOAD."""
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_review_response("download")

    api._active_reporter.submit_review_response.assert_called_once_with(
        ReviewAction.DOWNLOAD
    )


def test_submit_review_response_invalid_value_no_crash() -> None:
    """valor inválido não propaga ValueError; reporter não é chamado."""
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_review_response("invalid_action")  # não deve levantar

    api._active_reporter.submit_review_response.assert_not_called()


def test_submit_review_response_is_noop_when_no_active_reporter() -> None:
    """submit_review_response sem reporter ativo não levanta exceção."""
    api, _ = _make_api()

    api.submit_review_response("download")  # não deve levantar


# ---------------------------------------------------------------------------
# submit_overwrite_decision
# ---------------------------------------------------------------------------


def test_submit_overwrite_decision_delegates_to_reporter() -> None:
    """decisão válida ('replace') delegada ao _active_reporter como OverwriteDecision.REPLACE."""
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_overwrite_decision("replace")

    api._active_reporter.submit_overwrite_decision.assert_called_once_with(
        OverwriteDecision.REPLACE
    )


def test_submit_overwrite_decision_is_noop_when_no_active_reporter() -> None:
    """submit_overwrite_decision sem reporter ativo não levanta exceção."""
    api, _ = _make_api()

    api.submit_overwrite_decision("replace")  # não deve levantar


def test_submit_overwrite_decision_invalid_value_no_crash() -> None:
    """valor inválido não propaga ValueError; reporter não é chamado."""
    api, _ = _make_api()
    api._active_reporter = MagicMock()

    api.submit_overwrite_decision("invalid_decision")  # não deve levantar

    api._active_reporter.submit_overwrite_decision.assert_not_called()
