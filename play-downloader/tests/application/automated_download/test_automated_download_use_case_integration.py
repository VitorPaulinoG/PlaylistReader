"""Teste de integração end-to-end de `AutomatedDownloadUseCase` (task-016).

Fecha a vertical slice de Backend (Fase 4 da Seção 6 de `agents/plan.md`):
instancia `AutomatedDownloadUseCase` com os adapters REAIS de Infrastructure
(`YamlPlaylistParser`, `Id3MetadataWriter`, `YtDlpSearchProvider`,
`YtDlpTrackDownloader`, `SkippedTracksWriter`/`UnresolvedTracksWriter`/
`FailedTracksWriter`), mockando apenas `subprocess.run` (a única fronteira
externa real - `yt-dlp`) e usando `FakeDownloadReporter`
(`tests/fakes/fake_download_reporter.py`) como `DownloadReporter` - nunca
`unittest.mock.Mock` genérico para o reporter.

Como `Id3MetadataWriter` usa `mutagen` real sobre o arquivo "baixado", cada
simulação de `subprocess.run` que representa um download bem-sucedido cria
uma cópia real de `tests/fixtures/audio/sample.mp3` no `output_dir` (em vez
de um arquivo de bytes arbitrários) - sem isso, `mutagen.id3.ID3(...)`
levantaria erro ao tentar ler tags de um arquivo MP3 inválido.

`YtDlpSearchProvider` e `YtDlpTrackDownloader` fazem `import subprocess` no
nível de módulo - ambos compartilham a MESMA referência ao objeto módulo
`subprocess` em `sys.modules` (`import subprocess` nunca cria uma cópia).
Por isso este teste usa um ÚNICO ponto de patch (`subprocess.run`, global)
com um `side_effect` que decide a resposta simulada a partir do conteúdo do
comando (`--dump-json` identifica uma chamada de busca;
`--extract-audio`/`--audio-format` identifica uma chamada de download) -
mockar dois alvos de patch distintos (um por módulo) faria o segundo
`patch()` sobrescrever silenciosamente o primeiro (mesmo atributo, mesmo
objeto módulo), deixando o primeiro adapter chamando `yt-dlp` real.

4 cenários end-to-end exercitados (descrição completa da task-016):

1. download simples sem heurística, todas as faixas com sucesso simulado;
2. smart search com revisão, reporter fake respondendo DOWNLOAD/SKIP;
3. paginação limitando a 2 das 4 faixas do YAML fixture;
4. conflito de overwrite com "sempre substituir" acionado na primeira
   ocorrência, validando que a segunda ocorrência não aciona novo callback.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Callable
from unittest.mock import patch

import pytest

from play_downloader.application.automated_download.automated_download_options import (
    AutomatedDownloadOptions,
)
from play_downloader.application.automated_download.automated_download_use_case import (
    AutomatedDownloadUseCase,
)
from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
)
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError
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
from tests.fakes.fake_download_reporter import FakeDownloadReporter

_PLAYLIST_FIXTURE = (
    Path(__file__).resolve().parents[3]
    / "tests"
    / "fixtures"
    / "playlists"
    / "integration_playlist.yaml"
)
_AUDIO_FIXTURE = (
    Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "audio" / "sample.mp3"
)

#: Único alvo de patch para `subprocess.run` (ver docstring do módulo).
_SUBPROCESS_RUN = "subprocess.run"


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


def _make_use_case(
    output_dir: Path,
    reporter: FakeDownloadReporter,
    with_writers: bool = False,
) -> AutomatedDownloadUseCase:
    return AutomatedDownloadUseCase(
        parser=YamlPlaylistParser(),
        downloader=YtDlpTrackDownloader(),
        metadata_writer=Id3MetadataWriter(),
        search_provider=YtDlpSearchProvider(),
        reporter=reporter,
        skipped_writer=SkippedTracksWriter() if with_writers else None,
        unresolved_writer=UnresolvedTracksWriter() if with_writers else None,
        failed_writer=FailedTracksWriter() if with_writers else None,
    )


def _dispatching_run(
    download_handler: Callable[[list[str]], subprocess.CompletedProcess],
    search_handler: Callable[[list[str]], subprocess.CompletedProcess] | None = None,
) -> Callable[..., subprocess.CompletedProcess]:
    """Constrói um único `side_effect` de `subprocess.run` por tipo de comando.

    Despacha para `search_handler` quando o comando é uma busca
    (`--dump-json`) ou para `download_handler` quando é um download
    (`--extract-audio`) - nunca executa `yt-dlp` real (AssertionError em
    qualquer comando não reconhecido).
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


# --- Cenário 1: download simples, sem heurística, todas as faixas com sucesso ---


def test_simple_download_without_heuristic_downloads_all_tracks(tmp_path: Path) -> None:
    output_dir = tmp_path / "output"
    reporter = FakeDownloadReporter()
    use_case = _make_use_case(output_dir, reporter, with_writers=True)

    video_ids = iter(["video-1", "video-2", "video-3", "video-4"])

    def _download_handler(command: list[str]) -> subprocess.CompletedProcess:
        stdout = _fake_download_stdout(output_dir, next(video_ids))
        return _completed_process(returncode=0, stdout=stdout)

    with patch(_SUBPROCESS_RUN, side_effect=_dispatching_run(_download_handler)):
        summary = use_case.execute(
            _PLAYLIST_FIXTURE, output_dir, AutomatedDownloadOptions()
        )

    assert isinstance(summary, DownloadSummary)
    assert summary.total_tracks == 4
    assert summary.downloaded_count == 4
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 0
    assert summary.failed_count == 0
    assert all(result.status is DownloadStatus.DOWNLOADED for result in summary.results)

    # Nenhum manifesto é escrito - nenhuma faixa está em skipped/unresolved/failed.
    assert summary.skipped_manifest_path is None
    assert summary.unresolved_manifest_path is None
    assert summary.failed_manifest_path is None
    manifest_root = output_dir / ".play-downloader"
    assert not manifest_root.exists()

    # Metadados ID3 reais foram gravados (mutagen real, sem mock).
    from mutagen.id3 import ID3

    for result in summary.results:
        assert result.output_path is not None
        tags = ID3(str(result.output_path))
        assert tags["TIT2"].text == [result.track.display_title]


# --- Cenário 2: smart search com revisão (DOWNLOAD na 1a faixa, SKIP na 2a) ---


def test_smart_search_with_review_downloads_first_and_skips_second(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "output"
    reporter = FakeDownloadReporter(
        review_responses=[ReviewAction.DOWNLOAD, ReviewAction.SKIP]
    )
    use_case = _make_use_case(output_dir, reporter)

    options = AutomatedDownloadOptions(
        smart_search=True, review_search=True, page_size=2
    )

    search_stdout_by_track = {
        "Integration Track One": (
            '{"title": "Integration Track One - Live", "webpage_url": '
            '"https://www.youtube.com/watch?v=search-1", "channel": "Channel A", '
            '"duration": 200}\n'
        ),
        "Integration Track Two": (
            '{"title": "Integration Track Two - Live", "webpage_url": '
            '"https://www.youtube.com/watch?v=search-2", "channel": "Channel B", '
            '"duration": 210}\n'
        ),
    }

    def _search_handler(command: list[str]) -> subprocess.CompletedProcess:
        query_arg = command[-1]
        for track_title, stdout in search_stdout_by_track.items():
            if track_title in query_arg:
                return _completed_process(returncode=0, stdout=stdout)
        raise AssertionError(f"unexpected search query: {query_arg}")

    def _download_handler(command: list[str]) -> subprocess.CompletedProcess:
        stdout = _fake_download_stdout(output_dir, "search-1")
        return _completed_process(returncode=0, stdout=stdout)

    side_effect = _dispatching_run(_download_handler, _search_handler)
    with patch(_SUBPROCESS_RUN, side_effect=side_effect):
        summary = use_case.execute(_PLAYLIST_FIXTURE, output_dir, options)

    assert summary.total_tracks == 2
    assert summary.downloaded_count == 1
    assert summary.unresolved_count == 0
    assert summary.skipped_count == 1

    statuses = [result.status for result in summary.results]
    assert statuses == [DownloadStatus.DOWNLOADED, DownloadStatus.SKIPPED]

    # review_candidate foi chamado exatamente 1 vez por faixa, na ordem correta.
    assert len(reporter.review_candidate_calls) == 2
    first_call_track = reporter.review_candidate_calls[0][0]
    second_call_track = reporter.review_candidate_calls[1][0]
    assert first_call_track.title == "Integration Track One"
    assert second_call_track.title == "Integration Track Two"


# --- Cenário 3: paginação limita a 2 das 4 faixas do fixture ---


def test_pagination_processes_only_the_selected_subset_of_tracks(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "output"
    reporter = FakeDownloadReporter()
    use_case = _make_use_case(output_dir, reporter)

    options = AutomatedDownloadOptions(page_offset=1, page_size=2)

    video_ids = iter(["video-a", "video-b"])

    def _download_handler(command: list[str]) -> subprocess.CompletedProcess:
        stdout = _fake_download_stdout(output_dir, next(video_ids))
        return _completed_process(returncode=0, stdout=stdout)

    with patch(_SUBPROCESS_RUN, side_effect=_dispatching_run(_download_handler)):
        summary = use_case.execute(_PLAYLIST_FIXTURE, output_dir, options)

    assert summary.total_tracks == 2
    processed_titles = [result.track.title for result in summary.results]
    assert processed_titles == ["Integration Track Two", "Integration Track Three"]
    assert summary.downloaded_count == 2


# --- Cenário 4: conflito de overwrite com "sempre substituir" (AC-04) ---


def test_overwrite_conflict_with_replace_always_calls_confirm_overwrite_once(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "output"
    output_dir.mkdir(parents=True)
    reporter = FakeDownloadReporter(
        overwrite_responses=[OverwriteDecision.REPLACE_ALWAYS]
    )
    use_case = _make_use_case(output_dir, reporter)

    options = AutomatedDownloadOptions(page_size=2)

    # Pré-cria, no disco real, os arquivos de destino das 2 primeiras faixas
    # selecionadas pela paginação - simula que ambas já foram baixadas antes.
    downloader = YtDlpTrackDownloader()
    pre_existing_tracks = [
        Track(title="Integration Track One", artists=["Integration Artist A"]),
        Track(title="Integration Track Two", artists=["Integration Artist B"]),
    ]
    for track in pre_existing_tracks:
        target_path = downloader.resolve_target_path(track, output_dir)
        shutil.copyfile(_AUDIO_FIXTURE, target_path)

    video_ids = iter(["replaced-1", "replaced-2"])

    def _download_handler(command: list[str]) -> subprocess.CompletedProcess:
        stdout = _fake_download_stdout(output_dir, next(video_ids))
        return _completed_process(returncode=0, stdout=stdout)

    with patch(_SUBPROCESS_RUN, side_effect=_dispatching_run(_download_handler)):
        summary = use_case.execute(_PLAYLIST_FIXTURE, output_dir, options)

    # Apenas 1 chamada a confirm_overwrite, mesmo havendo 2 conflitos de
    # arquivo na mesma execução - a segunda ocorrência assume REPLACE
    # automaticamente após a primeira resposta REPLACE_ALWAYS (DA-09/AC-04).
    assert len(reporter.confirm_overwrite_calls) == 1
    assert summary.total_tracks == 2
    assert summary.downloaded_count == 2
    assert all(result.status is DownloadStatus.DOWNLOADED for result in summary.results)


# --- Caminho de erro: integração com o parser real (sem nenhum subprocess) ---


def test_use_case_with_real_adapters_propagates_parse_error_for_missing_yaml(
    tmp_path: Path,
) -> None:
    """Garante que `PlaylistParseError` real do adapter propaga sem ser engolida.

    Não é um dos 4 cenários "felizes" descritos na task, mas valida que a
    integração entre `AutomatedDownloadUseCase` e `YamlPlaylistParser` real
    se comporta como esperado também no caminho de erro (arquivo
    inexistente), sem nenhuma chamada a `subprocess.run`.
    """
    output_dir = tmp_path / "output"
    reporter = FakeDownloadReporter()
    use_case = _make_use_case(output_dir, reporter)

    missing_yaml = tmp_path / "does-not-exist.yaml"

    with pytest.raises(PlaylistParseError):
        use_case.execute(missing_yaml, output_dir, AutomatedDownloadOptions())
