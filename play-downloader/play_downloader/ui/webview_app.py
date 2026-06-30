"""Ponto de composição (DI manual) da janela desktop `play-downloader`.

Implementa a Fase 5 (task-021) de `agents/plan.md`: a função
`create_window()` instancia, via construtor, todos os adapters reais de
Infrastructure já implementados pelo Backend (`YtDlpTrackDownloader`,
`YamlPlaylistParser`, `Id3MetadataWriter`, `YtDlpSearchProvider`,
`SkippedTracksWriter`, `UnresolvedTracksWriter`, `FailedTracksWriter`) e cria
a `webview.Window` apontando para o `index.html` estático já existente em
`ui/web/`.

A partir da task-024 (Fase 6), `js_api` passa a ser a instância real de
`AutomatedDownloadApi` - único ponto de entrada JS→Python desta sprint.
`AutomatedDownloadApi` recebe, via construtor, os mesmos adapters de
Infrastructure compostos aqui (nenhuma instanciação de Infrastructure ocorre
dentro de `application/`/`ui/api/` - apenas neste módulo) mais um
`window_provider` (closure que retorna a `webview.Window` ativa, já que a
`Api` precisa da janela para abrir diálogos nativos e para
`WebviewDownloadReporter.evaluate_js`, mas a janela só existe depois de
`webview.create_window(...)` retornar).

A partir da task-008 (Sprint 2), `js_api` passa a ser `AppApi` — coordenador
que agrega `AutomatedDownloadApi` e `ManualDownloadApi`. `ManualDownloadApi`
recebe apenas os adapters que o modo manual usa (`downloader`,
`metadata_writer`, `search_provider`) — sem `parser` nem writers de
manifesto. `AppApi` recebe ambas as sub-apis e expõe todos os métodos de
forma plana ao JS (ver `agents/plan.md`, Q-01).

Ver DA-13/Fase 5 (Seção 6) e Seção 7 ("Pontos de Integração") de
`agents/plan.md`. Nenhuma instanciação de Infrastructure ocorre dentro de
`application/`/`domain/` - a composição manual (sem container de DI)
acontece exclusivamente neste único ponto de entrada, conforme
`docs/details/code-patterns.md` ("Injeção de Dependência") e
`docs/architecture.md` Seção 3 (regra de dependência).
"""

from __future__ import annotations

import logging
from pathlib import Path

import webview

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
from play_downloader.ui.api.app_api import AppApi
from play_downloader.ui.api.automated_download_api import AutomatedDownloadApi
from play_downloader.ui.api.manual_download_api import ManualDownloadApi
from play_downloader.ui.api.review_playlist_api import ReviewPlaylistApi

_WINDOW_TITLE = "play-downloader"

# `ui/web/index.html` vive ao lado deste módulo (`ui/webview_app.py`), dentro
# do mesmo pacote `play_downloader.ui` - resolvido via `Path(__file__).parent`
# para funcionar independente de onde o pacote for instalado (nunca um
# caminho absoluto hardcoded do ambiente de desenvolvimento, ver
# technicalNotes da task-021 em agents/tasks.json).
_INDEX_HTML_PATH = Path(__file__).resolve().parent / "web" / "index.html"

logger = logging.getLogger(__name__)


def create_window() -> webview.Window:
    """Compõe (DI manual) os adapters reais de Infrastructure e cria a janela.

    Instancia `YtDlpTrackDownloader`, `YamlPlaylistParser`,
    `Id3MetadataWriter`, `YtDlpSearchProvider` e os 3 writers de manifesto
    (`SkippedTracksWriter`/`UnresolvedTracksWriter`/`FailedTracksWriter`) -
    todos adapters reais de Infrastructure (Backend, task-011 a task-015) -
    e os injeta em uma única instância de `AutomatedDownloadApi` (Frontend,
    task-024), registrada como `js_api=` da janela criada.

    `AutomatedDownloadApi` recebe um `window_provider` (closure que retorna
    a janela criada por esta função) em vez da `webview.Window` diretamente,
    já que a `Api` é construída ANTES de `webview.create_window(...)`
    retornar (a própria chamada de `create_window` exige `js_api=` como
    argumento) - o provider resolve essa dependência circular sem recorrer a
    nenhum estado global ou variável mutável de módulo.
    """
    # Adapters reais de Infrastructure (DI manual) - nenhuma instanciação de
    # Infrastructure ocorre fora deste ponto de composição (regra de
    # dependência, docs/architecture.md Seção 3).
    track_downloader = YtDlpTrackDownloader()
    playlist_parser = YamlPlaylistParser()
    metadata_writer = Id3MetadataWriter()
    search_provider = YtDlpSearchProvider()
    skipped_writer = SkippedTracksWriter()
    unresolved_writer = UnresolvedTracksWriter()
    failed_writer = FailedTracksWriter()
    logger.debug("Adapters de Infrastructure compostos para a janela principal.")

    window_holder: dict[str, webview.Window] = {}

    automated_api = AutomatedDownloadApi(
        window_provider=lambda: window_holder["window"],
        parser=playlist_parser,
        downloader=track_downloader,
        metadata_writer=metadata_writer,
        search_provider=search_provider,
        skipped_writer=skipped_writer,
        unresolved_writer=unresolved_writer,
        failed_writer=failed_writer,
    )

    # ManualDownloadApi recebe apenas os adapters necessários para o modo
    # manual (sem parser YAML nem writers de manifesto — ver task-008 e
    # agents/plan.md Q-01).
    manual_api = ManualDownloadApi(
        window_provider=lambda: window_holder["window"],
        downloader=track_downloader,
        metadata_writer=metadata_writer,
        search_provider=search_provider,
    )

    # ReviewPlaylistApi recebe o mesmo playlist_parser já instanciado acima e
    # compartilhado com AutomatedDownloadApi — sem instanciar um segundo
    # YamlPlaylistParser (Sprint 3, task-005).
    review_api = ReviewPlaylistApi(
        window_provider=lambda: window_holder["window"],
        parser=playlist_parser,
    )

    # AppApi é o único objeto registrado como js_api= (Sprint 2). Agrega
    # AutomatedDownloadApi, ManualDownloadApi e ReviewPlaylistApi com delegação
    # plana (Q-01) e mecanismo de handoff "Melhorar Busca" (Q-02).
    app_api = AppApi(
        window_provider=lambda: window_holder["window"],
        automated=automated_api,
        manual=manual_api,
        review=review_api,
    )

    window = webview.create_window(
        title=_WINDOW_TITLE,
        url=str(_INDEX_HTML_PATH),
        js_api=app_api,
    )
    window_holder["window"] = window
    return window
