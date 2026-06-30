"""Teste de integração end-to-end de `ManualDownloadUseCase`.

Instancia `ManualDownloadUseCase` com os adapters REAIS de Infrastructure
(`YtDlpTrackDownloader`, `Id3MetadataWriter`, `YtDlpSearchProvider`),
mockando apenas `subprocess.run` (a única fronteira externa real — o
processo yt-dlp) e usando `FakeDownloadReporter`
(`tests/fakes/fake_download_reporter.py`) como `DownloadReporter`.

Segue o padrão de
`tests/application/automated_download/test_automated_download_use_case_integration.py`:
um único ponto de patch em `subprocess.run` com `side_effect` que inspeciona
os argumentos para distinguir chamada de busca (`--dump-json`) de chamada de
download (`--extract-audio`/`--audio-format`).

`YtDlpSearchProvider` e `YtDlpTrackDownloader` fazem `import subprocess` no
nível de módulo — ambos compartilham a MESMA referência ao objeto módulo
`subprocess` em `sys.modules`. Por isso este teste usa um ÚNICO ponto de
patch (`subprocess.run`, global) com um `side_effect` que decide a resposta
simulada a partir do conteúdo do comando — mockar dois alvos de patch
distintos (um por módulo) faria o segundo sobrescrever silenciosamente o
primeiro.

Para cenários de download com sucesso, copia o fixture de áudio
`tests/fixtures/audio/sample.mp3` para o `output_dir` antes de retornar o
mock de subprocess (necessário para `mutagen` real conseguir gravar metadados
depois).

3 cenários end-to-end:

1. download simples (smart_search=False): subprocess.run mockado com resposta
   de download bem-sucedido; resultado DOWNLOADED; metadata gravada no arquivo
   via Id3MetadataWriter real;
2. smart search + review (review_search=True): subprocess mockado para busca
   (retorna JSON de candidato) e download; FakeDownloadReporter responde
   ReviewAction.DOWNLOAD; resultado DOWNLOADED;
3. abort cooperativo: threading.Thread inicia execute(); subprocess.run
   mock bloqueia em threading.Event setado externamente; KeyboardInterrupt
   propagado de volta para execute() que encerra graciosamente;
   DownloadSummary com results=[] retornado.
"""

from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable
from unittest.mock import patch

from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
)
from play_downloader.application.manual_download.manual_download_options import (
    ManualDownloadOptions,
)
from play_downloader.application.manual_download.manual_download_use_case import (
    ManualDownloadUseCase,
)
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.infrastructure.downloaders.ytdlp_track_downloader import (
    YtDlpTrackDownloader,
)
from play_downloader.infrastructure.search.ytdlp_search_provider import (
    YtDlpSearchProvider,
)
from play_downloader.infrastructure.writers.id3_metadata_writer import (
    Id3MetadataWriter,
)
from tests.fakes.fake_download_reporter import FakeDownloadReporter

_AUDIO_FIXTURE = (
    Path(__file__).resolve().parents[3]
    / "tests"
    / "fixtures"
    / "audio"
    / "sample.mp3"
)

#: Único alvo de patch para `subprocess.run` (ver docstring do módulo).
_SUBPROCESS_RUN = "subprocess.run"


# ---------------------------------------------------------------------------
# Helpers compartilhados entre cenários
# ---------------------------------------------------------------------------


def _completed_process(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr
    )


def _is_search_command(command: list[str]) -> bool:
    return "--dump-json" in command


def _is_download_command(command: list[str]) -> bool:
    return "--extract-audio" in command


def _fake_download_stdout(output_dir: Path, video_id: str) -> str:
    """Simula a saída de `yt-dlp` para um download bem-sucedido.

    Cria uma cópia real de `sample.mp3` em `output_dir/<video_id>.mp3`
    (necessário para `mutagen` real conseguir gravar metadados depois) e
    retorna o stdout que o subprocess real produziria (`--print
    webpage_url` + `--print after_move:filepath`), conforme
    `YtDlpTrackDownloader._build_download_url_command`.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    extracted_path = output_dir / f"{video_id}.mp3"
    shutil.copyfile(_AUDIO_FIXTURE, extracted_path)
    return f"https://www.youtube.com/watch?v={video_id}\n{extracted_path}\n"


def _dispatching_run(
    download_handler: Callable[[list[str]], subprocess.CompletedProcess],
    search_handler: Callable[[list[str]], subprocess.CompletedProcess] | None = None,
) -> Callable[..., subprocess.CompletedProcess]:
    """Constrói um único `side_effect` de `subprocess.run` por tipo de comando.

    Despacha para `search_handler` quando o comando é uma busca
    (`--dump-json`) ou para `download_handler` quando é um download
    (`--extract-audio`) — levanta `AssertionError` em qualquer comando não
    reconhecido, garantindo que nenhuma chamada real ao `yt-dlp` ocorra.
    """

    def _run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        if _is_search_command(command):
            if search_handler is None:
                raise AssertionError(f"unexpected search command: {command}")
            return search_handler(command)
        if _is_download_command(command):
            return download_handler(command)
        raise AssertionError(f"unexpected subprocess command: {command}")

    return _run


def _make_use_case(reporter: FakeDownloadReporter) -> ManualDownloadUseCase:
    """Instancia `ManualDownloadUseCase` com todos os adapters de Infrastructure reais."""
    return ManualDownloadUseCase(
        downloader=YtDlpTrackDownloader(),
        metadata_writer=Id3MetadataWriter(),
        search_provider=YtDlpSearchProvider(),
        reporter=reporter,
    )


# ---------------------------------------------------------------------------
# Cenário 1: download simples (smart_search=False)
# ---------------------------------------------------------------------------


def test_simple_download_without_heuristic_is_downloaded(tmp_path: Path) -> None:
    """Download simples (smart_search=False) resulta em DOWNLOADED com metadata gravada.

    Verifica:
    - summary.downloaded_count == 1
    - result.status is DownloadStatus.DOWNLOADED
    - TIT2 gravada via Id3MetadataWriter real (mutagen sem mock)
    - Nenhuma chamada de busca a subprocess (search_handler=None)
    """
    output_dir = tmp_path / "output"
    track = Track(title="Simple Track", artists=["Artist One"])
    reporter = FakeDownloadReporter()
    use_case = _make_use_case(reporter)

    def _download_handler(command: list[str]) -> subprocess.CompletedProcess:
        stdout = _fake_download_stdout(output_dir, "video-1")
        return _completed_process(returncode=0, stdout=stdout)

    with patch(_SUBPROCESS_RUN, side_effect=_dispatching_run(_download_handler)):
        summary = use_case.execute(track, output_dir, ManualDownloadOptions())

    assert isinstance(summary, DownloadSummary)
    assert summary.total_tracks == 1
    assert summary.downloaded_count == 1
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 0
    assert summary.failed_count == 0
    assert len(summary.results) == 1
    assert summary.results[0].status is DownloadStatus.DOWNLOADED

    # Nenhum manifesto de relatório — Download Manual não produz manifests.
    assert summary.skipped_manifest_path is None
    assert summary.unresolved_manifest_path is None
    assert summary.failed_manifest_path is None

    # Metadados ID3 reais foram gravados (mutagen real, sem mock).
    from mutagen.id3 import ID3

    result = summary.results[0]
    assert result.output_path is not None
    tags = ID3(str(result.output_path))
    assert tags["TIT2"].text == [track.display_title]


# ---------------------------------------------------------------------------
# Cenário 2: smart search + review (FakeDownloadReporter responde DOWNLOAD)
# ---------------------------------------------------------------------------


def test_smart_search_with_review_downloads_track(tmp_path: Path) -> None:
    """Smart search com revisão: reporter responde DOWNLOAD, faixa é baixada.

    Verifica:
    - subprocess de busca invocado (--dump-json) e candidato parseado
    - reporter.review_candidate chamado exatamente uma vez com o track correto
    - subprocess de download invocado (--extract-audio)
    - resultado DOWNLOADED
    """
    output_dir = tmp_path / "output"
    track = Track(title="Search Track", artists=["Artist Two"])
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.DOWNLOAD])
    use_case = _make_use_case(reporter)

    options = ManualDownloadOptions(smart_search=True, review_search=True)

    search_stdout = (
        '{"title": "Search Track - Live", "webpage_url": '
        '"https://www.youtube.com/watch?v=search-1", "channel": "Channel A", '
        '"duration": 210}\n'
    )

    def _search_handler(command: list[str]) -> subprocess.CompletedProcess:
        return _completed_process(returncode=0, stdout=search_stdout)

    def _download_handler(command: list[str]) -> subprocess.CompletedProcess:
        stdout = _fake_download_stdout(output_dir, "search-1")
        return _completed_process(returncode=0, stdout=stdout)

    side_effect = _dispatching_run(_download_handler, _search_handler)
    with patch(_SUBPROCESS_RUN, side_effect=side_effect):
        summary = use_case.execute(track, output_dir, options)

    assert isinstance(summary, DownloadSummary)
    assert summary.total_tracks == 1
    assert summary.downloaded_count == 1
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 0
    assert summary.failed_count == 0

    assert len(summary.results) == 1
    assert summary.results[0].status is DownloadStatus.DOWNLOADED

    # review_candidate chamado uma vez, com o track correto.
    assert len(reporter.review_candidate_calls) == 1
    reviewed_track = reporter.review_candidate_calls[0][0]
    assert reviewed_track.title == track.title
    assert reviewed_track.artists == track.artists

    # on_collection_finished chamado exatamente uma vez.
    assert len(reporter.collection_finished_calls) == 1


# ---------------------------------------------------------------------------
# Cenário 3: abort cooperativo via KeyboardInterrupt
# ---------------------------------------------------------------------------


def test_abort_cooperative_returns_empty_summary(tmp_path: Path) -> None:
    """Abort cooperativo: execute() retorna DownloadSummary com results=[].

    Usa `threading.Thread` para iniciar `execute()` como em produção
    (ManualDownloadApi também inicia a execução em uma thread dedicada).
    O mock de `subprocess.run` bloqueia em um `threading.Event` controlado
    pelo thread principal; quando o evento é setado, o mock levanta
    `KeyboardInterrupt`, que propaga de volta pela pilha até `execute()`,
    onde é capturado por `except KeyboardInterrupt: pass`.

    `execute()` sempre chama `on_collection_finished` antes de retornar —
    mesmo no caminho de abort — garantindo que o reporter receba o summary
    vazio.
    """
    output_dir = tmp_path / "output"
    track = Track(title="Aborted Track", artists=["Abort Artist"])
    reporter = FakeDownloadReporter()
    use_case = _make_use_case(reporter)

    abort_event = threading.Event()
    summary_holder: list[DownloadSummary] = []

    def _download_handler(command: list[str]) -> subprocess.CompletedProcess:
        # Bloqueia até o thread principal sinalizar o abort.
        abort_event.wait(timeout=5.0)
        raise KeyboardInterrupt()

    def _run() -> None:
        with patch(_SUBPROCESS_RUN, side_effect=_dispatching_run(_download_handler)):
            result = use_case.execute(track, output_dir, ManualDownloadOptions())
            summary_holder.append(result)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    # Seta abort imediatamente após iniciar a thread — o daemon=True evita
    # deadlock caso o timeout do join seja atingido.
    abort_event.set()
    thread.join(timeout=10.0)

    assert not thread.is_alive(), "Thread should have terminated after abort"
    assert len(summary_holder) == 1, "execute() should have returned a summary even after abort"

    summary = summary_holder[0]
    assert isinstance(summary, DownloadSummary)
    assert summary.results == []
    assert summary.total_tracks == 1
    assert summary.downloaded_count == 0
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 0
    assert summary.failed_count == 0

    # on_collection_finished chamado exatamente uma vez, mesmo após abort.
    assert len(reporter.collection_finished_calls) == 1
    assert reporter.collection_finished_calls[0].results == []
