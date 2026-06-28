"""Testes de `play_downloader.ui.webview_app` (composição/DI manual, task-021,
estendido pela task-024 para injetar a instância real de `AutomatedDownloadApi`).

Mocka `webview.create_window` inteiramente - nenhum teste desta suíte abre
uma janela real (GTK/Qt), pois isso exigiria um ambiente gráfico/display
disponível em CI, inviável e fora do escopo de teste automatizado (ver
DA-14 parte 2 em `agents/plan.md` - validação real de UI é manual).
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from play_downloader.infrastructure.downloaders.ytdlp_track_downloader import (
    YtDlpTrackDownloader,
)
from play_downloader.infrastructure.parsers.yaml_playlist_parser import (
    YamlPlaylistParser,
)
from play_downloader.infrastructure.search.ytdlp_search_provider import (
    YtDlpSearchProvider,
)
from play_downloader.infrastructure.writers.failed_tracks_writer import (
    FailedTracksWriter,
)
from play_downloader.infrastructure.writers.id3_metadata_writer import (
    Id3MetadataWriter,
)
from play_downloader.infrastructure.writers.skipped_tracks_writer import (
    SkippedTracksWriter,
)
from play_downloader.infrastructure.writers.unresolved_tracks_writer import (
    UnresolvedTracksWriter,
)
from play_downloader.ui import webview_app
from play_downloader.ui.api.automated_download_api import AutomatedDownloadApi


def test_create_window_calls_webview_create_window_with_index_html_url() -> None:
    """`create_window()` cria a janela apontando para o `index.html` real."""
    with patch.object(webview_app.webview, "create_window") as mock_create_window:
        mock_create_window.return_value = MagicMock()

        result = webview_app.create_window()

        mock_create_window.assert_called_once()
        _, kwargs = mock_create_window.call_args
        assert kwargs["title"] == "play-downloader"
        assert kwargs["url"] == str(webview_app._INDEX_HTML_PATH)
        assert result is mock_create_window.return_value


def test_create_window_url_points_to_existing_index_html_file() -> None:
    """O caminho resolvido para `index.html` existe e é absoluto."""
    index_html_path = webview_app._INDEX_HTML_PATH

    assert index_html_path.is_absolute()
    assert index_html_path.name == "index.html"
    assert index_html_path.exists()


def test_create_window_uses_real_automated_download_api_as_js_api() -> None:
    """`js_api=` é a instância real de `AutomatedDownloadApi` (task-024) -
    substitui o placeholder `None` da task-021."""
    with patch.object(webview_app.webview, "create_window") as mock_create_window:
        mock_create_window.return_value = MagicMock()

        webview_app.create_window()

        _, kwargs = mock_create_window.call_args
        assert isinstance(kwargs["js_api"], AutomatedDownloadApi)


def test_create_window_js_api_window_provider_resolves_to_created_window() -> None:
    """O `window_provider` injetado em `AutomatedDownloadApi` resolve para a
    própria janela criada por `create_window()` (resolve a dependência
    circular: a `Api` precisa existir antes de `create_window` retornar)."""
    with patch.object(webview_app.webview, "create_window") as mock_create_window:
        fake_window = MagicMock()
        mock_create_window.return_value = fake_window

        result = webview_app.create_window()

        _, kwargs = mock_create_window.call_args
        api: AutomatedDownloadApi = kwargs["js_api"]
        assert api._window_provider() is fake_window
        assert result is fake_window


def test_create_window_instantiates_real_infrastructure_adapters() -> None:
    """`create_window()` instancia, via construtor, os 7 adapters reais de
    Infrastructure (DI manual) - nenhuma instanciação de Infrastructure deve
    ocorrer fora deste ponto de composição (docs/architecture.md Seção 3)."""
    constructed_classes: list[type] = []

    def _track(cls: type) -> type:
        class _Wrapped(cls):  # type: ignore[misc]
            def __init__(self, *args: object, **kwargs: object) -> None:
                constructed_classes.append(cls)
                super().__init__(*args, **kwargs)

        return _Wrapped

    with (
        patch.object(webview_app.webview, "create_window", return_value=MagicMock()),
        patch.object(webview_app, "YtDlpTrackDownloader", _track(YtDlpTrackDownloader)),
        patch.object(webview_app, "YamlPlaylistParser", _track(YamlPlaylistParser)),
        patch.object(webview_app, "Id3MetadataWriter", _track(Id3MetadataWriter)),
        patch.object(webview_app, "YtDlpSearchProvider", _track(YtDlpSearchProvider)),
        patch.object(webview_app, "SkippedTracksWriter", _track(SkippedTracksWriter)),
        patch.object(webview_app, "UnresolvedTracksWriter", _track(UnresolvedTracksWriter)),
        patch.object(webview_app, "FailedTracksWriter", _track(FailedTracksWriter)),
    ):
        webview_app.create_window()

    assert YtDlpTrackDownloader in constructed_classes
    assert YamlPlaylistParser in constructed_classes
    assert Id3MetadataWriter in constructed_classes
    assert YtDlpSearchProvider in constructed_classes
    assert SkippedTracksWriter in constructed_classes
    assert UnresolvedTracksWriter in constructed_classes
    assert FailedTracksWriter in constructed_classes


def test_index_html_path_constant_is_resolved_relative_to_module_file() -> None:
    """O path do `index.html` é resolvido via `Path(__file__).parent`, nunca
    um caminho absoluto hardcoded do ambiente de desenvolvimento (ver
    technicalNotes da task-021)."""
    expected_path = Path(webview_app.__file__).resolve().parent / "web" / "index.html"

    assert webview_app._INDEX_HTML_PATH == expected_path
