"""Testes de `AutomatedDownloadUseCase` (DA-07, DA-08, DA-09, DA-10).

Usa fakes leves (não `unittest.mock.Mock` genérico) para os 5 Ports
obrigatórios e os 3 writers opcionais, configuráveis por cenário - evita
over-mocking e deixa o comportamento de cada teste explícito e legível.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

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
from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.playlist import Playlist
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.domain.errors.search_resolution_error import SearchResolutionError
from play_downloader.infrastructure.downloaders.download_artifact import (
    DownloadArtifact,
)


# --- Fakes de Ports (in-memory, configuráveis por cenário) ---


@dataclass(slots=True)
class FakePlaylistParser:
    playlist: Playlist

    def parse(self, path: Path) -> Playlist:
        return self.playlist


@dataclass(slots=True)
class FakeMetadataWriter:
    written: list[tuple[Path, Track]] = field(default_factory=list)

    def write(self, filepath: Path, track: Track) -> None:
        self.written.append((filepath, track))


@dataclass(slots=True)
class FakeTrackDownloader:
    """Downloader fake: por padrão, baixa com sucesso para um Path determinístico.

    `existing_targets` simula arquivos já existentes em disco (sem usar
    filesystem real) - `resolve_target_path` é sempre puro/determinístico,
    e `Path.exists()` não é chamado pelo caso de uso diretamente (apenas
    indiretamente, através do retorno simulado aqui).
    """

    download_calls: list[tuple[Track, bool]] = field(default_factory=list)
    download_candidate_calls: list[tuple[Track, Candidate, bool]] = field(
        default_factory=list
    )
    existing_targets: set[str] = field(default_factory=set)
    fail_with: DownloadError | None = None

    def resolve_target_path(self, track: Track, output_dir: Path) -> Path:
        return output_dir / f"{track.title}.mp3"

    def download(
        self, track: Track, output_dir: Path, overwrite: bool = False
    ) -> DownloadArtifact:
        self.download_calls.append((track, overwrite))
        if self.fail_with is not None:
            raise self.fail_with
        target = self.resolve_target_path(track, output_dir)
        return DownloadArtifact(filepath=target, source_url="https://example.com/x")

    def download_from_url(
        self, track: Track, url: str, output_dir: Path, overwrite: bool = False
    ) -> DownloadArtifact:
        raise NotImplementedError("not used by AutomatedDownloadUseCase")

    def download_candidate(
        self,
        track: Track,
        candidate: Candidate,
        output_dir: Path,
        overwrite: bool = False,
    ) -> DownloadArtifact:
        self.download_candidate_calls.append((track, candidate, overwrite))
        if self.fail_with is not None:
            raise self.fail_with
        target = self.resolve_target_path(track, output_dir)
        return DownloadArtifact(filepath=target, source_url=candidate.url)

    def is_target_existing(self, track: Track, output_dir: Path) -> bool:
        return f"{track.title}.mp3" in self.existing_targets


@dataclass(slots=True)
class FakeSearchProvider:
    candidates_by_track_title: dict[str, list[Candidate]] = field(default_factory=dict)
    ranked_by_track_title: dict[str, list[Candidate]] = field(default_factory=dict)
    fail_with: SearchResolutionError | None = None
    search_calls: list[str] = field(default_factory=list)

    def search_candidates(self, track: Track, candidate_count: int) -> list[Candidate]:
        self.search_calls.append(track.title)
        if self.fail_with is not None:
            raise self.fail_with
        return self.candidates_by_track_title.get(track.title, [])

    def rank_candidates(
        self, track: Track, candidates: list[Candidate]
    ) -> list[Candidate]:
        return self.ranked_by_track_title.get(track.title, candidates)


@dataclass(slots=True)
class FakeDownloadReporter:
    """Reporter fake: registra todas as chamadas e responde de forma configurável."""

    review_responses: list[ReviewAction] = field(default_factory=list)
    overwrite_responses: list[OverwriteDecision] = field(default_factory=list)
    abort_after_track_started: int | None = None

    collection_started_calls: list[tuple[str, int]] = field(default_factory=list)
    track_started_calls: list[tuple[int, int, Track]] = field(default_factory=list)
    track_skipped_calls: list[DownloadResult] = field(default_factory=list)
    track_downloaded_calls: list[DownloadResult] = field(default_factory=list)
    track_failed_calls: list[DownloadResult] = field(default_factory=list)
    track_unresolved_calls: list[DownloadResult] = field(default_factory=list)
    collection_finished_calls: list[DownloadSummary] = field(default_factory=list)
    review_candidate_calls: list[tuple[Track, int, int, Candidate]] = field(
        default_factory=list
    )
    confirm_overwrite_calls: list[tuple[Track, Path]] = field(default_factory=list)

    def on_collection_started(self, label: str, total_tracks: int) -> None:
        self.collection_started_calls.append((label, total_tracks))

    def on_track_started(self, index: int, total_tracks: int, track: Track) -> None:
        self.track_started_calls.append((index, total_tracks, track))
        if self.abort_after_track_started == index:
            raise KeyboardInterrupt()

    def on_track_skipped(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self.track_skipped_calls.append(result)

    def on_track_downloaded(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self.track_downloaded_calls.append(result)

    def on_track_failed(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self.track_failed_calls.append(result)

    def on_track_unresolved(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        self.track_unresolved_calls.append(result)

    def on_collection_finished(self, summary: DownloadSummary) -> None:
        self.collection_finished_calls.append(summary)

    def review_candidate(
        self,
        track: Track,
        candidate_index: int,
        total_candidates: int,
        candidate: Candidate,
    ) -> ReviewAction:
        self.review_candidate_calls.append(
            (track, candidate_index, total_candidates, candidate)
        )
        index = len(self.review_candidate_calls) - 1
        return self.review_responses[index]

    def confirm_overwrite(self, track: Track, existing_path: Path) -> OverwriteDecision:
        self.confirm_overwrite_calls.append((track, existing_path))
        index = len(self.confirm_overwrite_calls) - 1
        return self.overwrite_responses[index]


@dataclass(slots=True)
class FakeManifestWriter:
    """Writer de relatório fake (skipped/unresolved/failed) - registra chamadas."""

    calls: list[tuple[Path, str, list[DownloadResult]]] = field(default_factory=list)
    return_path: Path | None = None

    def write(
        self, output_dir: Path, playlist_name: str, results: list[DownloadResult]
    ) -> Path | None:
        self.calls.append((output_dir, playlist_name, results))
        return self.return_path


def _track(title: str = "Track A", **kwargs) -> Track:
    return Track(title=title, artists=["Artist A"], **kwargs)


def _candidate(title: str = "Candidate", score: float = 0.0, url: str = "https://x") -> Candidate:
    return Candidate(title=title, url=url, channel="Channel", duration=120, score=score)


def _make_use_case(
    tracks: list[Track] | None = None,
    parser: FakePlaylistParser | None = None,
    downloader: FakeTrackDownloader | None = None,
    metadata_writer: FakeMetadataWriter | None = None,
    search_provider: FakeSearchProvider | None = None,
    reporter: FakeDownloadReporter | None = None,
    skipped_writer: FakeManifestWriter | None = None,
    unresolved_writer: FakeManifestWriter | None = None,
    failed_writer: FakeManifestWriter | None = None,
) -> tuple[AutomatedDownloadUseCase, dict]:
    if tracks is None:
        tracks = [_track()]
    parser = parser or FakePlaylistParser(
        playlist=Playlist(name="My Playlist", tracks=tracks, source_path=Path("p.yaml"))
    )
    downloader = downloader or FakeTrackDownloader()
    metadata_writer = metadata_writer or FakeMetadataWriter()
    search_provider = search_provider or FakeSearchProvider()
    reporter = reporter or FakeDownloadReporter()

    use_case = AutomatedDownloadUseCase(
        parser=parser,
        downloader=downloader,
        metadata_writer=metadata_writer,
        search_provider=search_provider,
        reporter=reporter,
        skipped_writer=skipped_writer,
        unresolved_writer=unresolved_writer,
        failed_writer=failed_writer,
    )
    fakes = {
        "parser": parser,
        "downloader": downloader,
        "metadata_writer": metadata_writer,
        "search_provider": search_provider,
        "reporter": reporter,
    }
    return use_case, fakes


# --- Sem heurística (download simples) ---


def test_execute_downloads_all_tracks_without_heuristic(tmp_path: Path) -> None:
    tracks = [_track("Track A"), _track("Track B")]
    use_case, fakes = _make_use_case(tracks=tracks)

    summary = use_case.execute(
        tmp_path / "playlist.yaml", tmp_path, AutomatedDownloadOptions()
    )

    assert summary.total_tracks == 2
    assert summary.downloaded_count == 2
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 0
    assert summary.failed_count == 0
    assert len(summary.results) == 2
    assert all(result.status is DownloadStatus.DOWNLOADED for result in summary.results)
    assert fakes["downloader"].download_calls == [
        (tracks[0], False),
        (tracks[1], False),
    ]
    assert fakes["metadata_writer"].written  # metadata foi escrita para ambas


def test_execute_notifies_reporter_in_expected_order(tmp_path: Path) -> None:
    tracks = [_track("Track A")]
    use_case, fakes = _make_use_case(tracks=tracks)

    use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    reporter = fakes["reporter"]
    assert reporter.collection_started_calls == [("My Playlist", 1)]
    assert len(reporter.track_started_calls) == 1
    assert len(reporter.track_downloaded_calls) == 1
    assert len(reporter.collection_finished_calls) == 1


def test_execute_returns_download_summary_instance(tmp_path: Path) -> None:
    use_case, _ = _make_use_case()

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    assert isinstance(summary, DownloadSummary)


# --- Paginação (AC-03) ---


def test_execute_applies_page_offset_and_page_size(tmp_path: Path) -> None:
    tracks = [_track(f"Track {i}") for i in range(5)]
    use_case, fakes = _make_use_case(tracks=tracks)

    options = AutomatedDownloadOptions(page_offset=2, page_size=2)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.total_tracks == 2
    downloaded_titles = [result.track.title for result in summary.results]
    assert downloaded_titles == ["Track 2", "Track 3"]


def test_execute_with_page_offset_beyond_list_length_yields_empty_collection(
    tmp_path: Path,
) -> None:
    tracks = [_track("Only Track")]
    use_case, _ = _make_use_case(tracks=tracks)

    options = AutomatedDownloadOptions(page_offset=10)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.total_tracks == 0
    assert summary.results == []


# --- DownloadError pontual por faixa (não interrompe as demais) ---


def test_download_error_on_one_track_marks_it_failed_without_stopping_others(
    tmp_path: Path,
) -> None:
    tracks = [_track("Track A"), _track("Track B")]

    class FlakyDownloader(FakeTrackDownloader):
        def download(
            self, track: Track, output_dir: Path, overwrite: bool = False
        ) -> DownloadArtifact:
            if track.title == "Track A":
                raise DownloadError("yt-dlp failed for Track A")
            return super().download(track, output_dir, overwrite=overwrite)

    downloader = FlakyDownloader()
    use_case, fakes = _make_use_case(tracks=tracks, downloader=downloader)

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    assert summary.total_tracks == 2
    assert summary.failed_count == 1
    assert summary.downloaded_count == 1
    statuses = [result.status for result in summary.results]
    assert statuses == [DownloadStatus.FAILED, DownloadStatus.DOWNLOADED]
    assert "yt-dlp failed for Track A" in summary.results[0].error


def test_search_resolution_error_marks_track_failed(tmp_path: Path) -> None:
    tracks = [_track("Track A")]
    search_provider = FakeSearchProvider(fail_with=SearchResolutionError("boom"))
    use_case, _ = _make_use_case(tracks=tracks, search_provider=search_provider)

    options = AutomatedDownloadOptions(smart_search=True)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.failed_count == 1
    assert summary.results[0].status is DownloadStatus.FAILED
    assert "boom" in summary.results[0].error


# --- Smart search sem revisão ---


def test_smart_search_without_review_downloads_best_candidate_above_minimum_score(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    good_candidate = _candidate("Good Match", score=80.0, url="https://good")
    search_provider = FakeSearchProvider(
        candidates_by_track_title={"Track A": [good_candidate]},
        ranked_by_track_title={"Track A": [good_candidate]},
    )
    use_case, fakes = _make_use_case(tracks=[track], search_provider=search_provider)

    options = AutomatedDownloadOptions(smart_search=True, review_search=False)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.downloaded_count == 1
    assert summary.results[0].status is DownloadStatus.DOWNLOADED
    downloader: FakeTrackDownloader = fakes["downloader"]
    assert downloader.download_candidate_calls == [(track, good_candidate, False)]


def test_smart_search_without_review_marks_unresolved_below_minimum_score(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    weak_candidate = _candidate("Weak Match", score=10.0)
    search_provider = FakeSearchProvider(
        candidates_by_track_title={"Track A": [weak_candidate]},
        ranked_by_track_title={"Track A": [weak_candidate]},
    )
    use_case, fakes = _make_use_case(tracks=[track], search_provider=search_provider)

    options = AutomatedDownloadOptions(smart_search=True, review_search=False)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.unresolved_count == 1
    assert summary.results[0].status is DownloadStatus.UNRESOLVED
    downloader: FakeTrackDownloader = fakes["downloader"]
    assert downloader.download_candidate_calls == []


def test_smart_search_without_review_marks_unresolved_when_no_candidates_found(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    search_provider = FakeSearchProvider(candidates_by_track_title={"Track A": []})
    use_case, _ = _make_use_case(tracks=[track], search_provider=search_provider)

    options = AutomatedDownloadOptions(smart_search=True, review_search=False)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.unresolved_count == 1
    assert summary.results[0].status is DownloadStatus.UNRESOLVED


# --- Smart search com revisão (AC-02) ---


def test_smart_search_with_review_downloads_on_download_action(tmp_path: Path) -> None:
    track = _track("Track A")
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates_by_track_title={"Track A": [candidate]},
        ranked_by_track_title={"Track A": [candidate]},
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.DOWNLOAD])
    use_case, fakes = _make_use_case(
        tracks=[track], search_provider=search_provider, reporter=reporter
    )

    options = AutomatedDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.downloaded_count == 1
    assert len(reporter.review_candidate_calls) == 1
    review_call = reporter.review_candidate_calls[0]
    assert review_call == (track, 1, 1, candidate)


def test_smart_search_with_review_next_advances_to_second_candidate(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    first_candidate = _candidate("First", score=50.0)
    second_candidate = _candidate("Second", score=80.0)
    search_provider = FakeSearchProvider(
        candidates_by_track_title={"Track A": [first_candidate, second_candidate]},
        ranked_by_track_title={"Track A": [first_candidate, second_candidate]},
    )
    reporter = FakeDownloadReporter(
        review_responses=[ReviewAction.NEXT, ReviewAction.DOWNLOAD]
    )
    use_case, fakes = _make_use_case(
        tracks=[track], search_provider=search_provider, reporter=reporter
    )

    options = AutomatedDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.downloaded_count == 1
    assert len(reporter.review_candidate_calls) == 2
    downloader: FakeTrackDownloader = fakes["downloader"]
    assert downloader.download_candidate_calls == [(track, second_candidate, False)]


def test_smart_search_with_review_skip_marks_track_skipped_without_downloading(
    tmp_path: Path,
) -> None:
    """`ReviewAction.SKIP` é uma escolha explícita do usuário, não uma falha
    da heurística - deve resultar em `DownloadStatus.SKIPPED` (refletido em
    `summary.skipped_count`, painel "Puladas"), nunca `UNRESOLVED` (painel
    "Não Resolvidas"). Ver docstring de `DownloadStatus` em
    `domain/entities/download_status.py`.
    """
    track = _track("Track A")
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates_by_track_title={"Track A": [candidate]},
        ranked_by_track_title={"Track A": [candidate]},
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.SKIP])
    use_case, fakes = _make_use_case(
        tracks=[track], search_provider=search_provider, reporter=reporter
    )

    options = AutomatedDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.skipped_count == 1
    assert summary.unresolved_count == 0
    assert summary.downloaded_count == 0
    downloader: FakeTrackDownloader = fakes["downloader"]
    assert downloader.download_candidate_calls == []


def test_smart_search_with_review_exhausting_all_candidates_marks_unresolved(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates_by_track_title={"Track A": [candidate]},
        ranked_by_track_title={"Track A": [candidate]},
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.NEXT])
    use_case, _ = _make_use_case(
        tracks=[track], search_provider=search_provider, reporter=reporter
    )

    options = AutomatedDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert summary.unresolved_count == 1


def test_smart_search_with_review_abort_raises_keyboard_interrupt_handled_at_loop_level(
    tmp_path: Path,
) -> None:
    tracks = [_track("Track A"), _track("Track B")]
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates_by_track_title={
            "Track A": [candidate],
            "Track B": [candidate],
        },
        ranked_by_track_title={
            "Track A": [candidate],
            "Track B": [candidate],
        },
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.ABORT])
    use_case, fakes = _make_use_case(
        tracks=tracks, search_provider=search_provider, reporter=reporter
    )

    options = AutomatedDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    # Apenas a primeira faixa chegou a ser processada antes do abort;
    # nenhum DownloadResult é adicionado para a faixa abortada.
    assert summary.results == []
    assert len(reporter.track_started_calls) == 1
    assert len(reporter.collection_finished_calls) == 1


# --- Overwrite (DA-09, AC-04) ---


def test_overwrite_conflict_calls_confirm_overwrite_and_replaces(tmp_path: Path) -> None:
    track = _track("Track A")
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter(overwrite_responses=[OverwriteDecision.REPLACE])
    use_case, fakes = _make_use_case(
        tracks=[track], downloader=downloader, reporter=reporter
    )

    # Simula conflito: o caminho de destino calculado já existe no disco real.
    output_dir = tmp_path
    target_path = downloader.resolve_target_path(track, output_dir)
    target_path.write_bytes(b"already exists")

    summary = use_case.execute(tmp_path / "p.yaml", output_dir, AutomatedDownloadOptions())

    assert len(reporter.confirm_overwrite_calls) == 1
    assert reporter.confirm_overwrite_calls[0] == (track, target_path)
    assert downloader.download_calls == [(track, True)]
    assert summary.downloaded_count == 1


def test_overwrite_conflict_with_replace_always_skips_callback_on_next_conflicts(
    tmp_path: Path,
) -> None:
    tracks = [_track("Track A"), _track("Track B")]
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter(
        overwrite_responses=[OverwriteDecision.REPLACE_ALWAYS]
    )
    use_case, fakes = _make_use_case(
        tracks=tracks, downloader=downloader, reporter=reporter
    )

    output_dir = tmp_path
    for track in tracks:
        downloader.resolve_target_path(track, output_dir).write_bytes(b"exists")

    summary = use_case.execute(tmp_path / "p.yaml", output_dir, AutomatedDownloadOptions())

    # Apenas 1 chamada a confirm_overwrite, mesmo com 2 conflitos na execução.
    assert len(reporter.confirm_overwrite_calls) == 1
    assert downloader.download_calls == [
        (tracks[0], True),
        (tracks[1], True),
    ]
    assert summary.downloaded_count == 2


def test_overwrite_conflict_with_skip_marks_track_skipped_without_downloading(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter(overwrite_responses=[OverwriteDecision.SKIP])
    use_case, fakes = _make_use_case(
        tracks=[track], downloader=downloader, reporter=reporter
    )

    output_dir = tmp_path
    downloader.resolve_target_path(track, output_dir).write_bytes(b"exists")

    summary = use_case.execute(tmp_path / "p.yaml", output_dir, AutomatedDownloadOptions())

    assert summary.skipped_count == 1
    assert summary.results[0].status is DownloadStatus.SKIPPED
    assert downloader.download_calls == []


def test_no_conflict_when_target_path_does_not_exist_never_calls_confirm_overwrite(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    use_case, fakes = _make_use_case(tracks=[track])

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    reporter: FakeDownloadReporter = fakes["reporter"]
    assert reporter.confirm_overwrite_calls == []
    assert summary.downloaded_count == 1


def test_options_overwrite_true_never_calls_confirm_overwrite(tmp_path: Path) -> None:
    track = _track("Track A")
    downloader = FakeTrackDownloader()
    use_case, fakes = _make_use_case(tracks=[track], downloader=downloader)

    output_dir = tmp_path
    downloader.resolve_target_path(track, output_dir).write_bytes(b"exists")

    options = AutomatedDownloadOptions(overwrite=True)
    summary = use_case.execute(tmp_path / "p.yaml", output_dir, options)

    reporter: FakeDownloadReporter = fakes["reporter"]
    assert reporter.confirm_overwrite_calls == []
    assert downloader.download_calls == [(track, True)]
    assert summary.downloaded_count == 1


# --- Artifact skipped (defesa em profundidade do downloader) ---


def test_artifact_skipped_marks_track_skipped(tmp_path: Path) -> None:
    track = _track("Track A")

    class SkippingDownloader(FakeTrackDownloader):
        def download(self, track: Track, output_dir: Path, overwrite: bool = False) -> DownloadArtifact:
            target = self.resolve_target_path(track, output_dir)
            return DownloadArtifact(filepath=target, skipped=True)

    downloader = SkippingDownloader()
    use_case, _ = _make_use_case(tracks=[track], downloader=downloader)

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    assert summary.skipped_count == 1
    assert summary.results[0].status is DownloadStatus.SKIPPED


def test_artifact_with_no_filepath_marks_track_unresolved(tmp_path: Path) -> None:
    track = _track("Track A")

    class UnresolvingDownloader(FakeTrackDownloader):
        def download(self, track: Track, output_dir: Path, overwrite: bool = False) -> DownloadArtifact:
            return DownloadArtifact(filepath=None, source_url="No suitable video was found.")

    downloader = UnresolvingDownloader()
    use_case, _ = _make_use_case(tracks=[track], downloader=downloader)

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    assert summary.unresolved_count == 1
    assert summary.results[0].error == "No suitable video was found."


# --- Abort cooperativo fora de review_candidate (AC-05) ---


def test_keyboard_interrupt_during_on_track_started_stops_loop_preserving_partial_results(
    tmp_path: Path,
) -> None:
    tracks = [_track("Track A"), _track("Track B"), _track("Track C")]
    reporter = FakeDownloadReporter(abort_after_track_started=2)
    use_case, fakes = _make_use_case(tracks=tracks, reporter=reporter)

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    # Track A foi processada e baixada antes do abort no início de Track B.
    assert summary.total_tracks == 3
    assert len(summary.results) == 1
    assert summary.results[0].track.title == "Track A"
    assert summary.downloaded_count == 1
    assert len(reporter.collection_finished_calls) == 1


# --- Manifests condicionais (DA-02) ---


def test_writers_are_not_called_when_no_tracks_in_their_status(tmp_path: Path) -> None:
    track = _track("Track A")
    skipped_writer = FakeManifestWriter()
    unresolved_writer = FakeManifestWriter()
    failed_writer = FakeManifestWriter()
    use_case, _ = _make_use_case(
        tracks=[track],
        skipped_writer=skipped_writer,
        unresolved_writer=unresolved_writer,
        failed_writer=failed_writer,
    )

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    assert summary.downloaded_count == 1
    assert skipped_writer.calls == []
    assert unresolved_writer.calls == []
    assert failed_writer.calls == []
    assert summary.skipped_manifest_path is None
    assert summary.unresolved_manifest_path is None
    assert summary.failed_manifest_path is None


def test_skipped_writer_is_called_when_at_least_one_track_skipped(tmp_path: Path) -> None:
    track = _track("Track A")
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter(overwrite_responses=[OverwriteDecision.SKIP])
    skipped_writer = FakeManifestWriter(return_path=tmp_path / "manifest.yaml")
    use_case, _ = _make_use_case(
        tracks=[track],
        downloader=downloader,
        reporter=reporter,
        skipped_writer=skipped_writer,
    )

    output_dir = tmp_path
    downloader.resolve_target_path(track, output_dir).write_bytes(b"exists")

    summary = use_case.execute(tmp_path / "p.yaml", output_dir, AutomatedDownloadOptions())

    assert len(skipped_writer.calls) == 1
    assert summary.skipped_manifest_path == tmp_path / "manifest.yaml"


def test_unresolved_writer_is_called_when_at_least_one_track_unresolved(
    tmp_path: Path,
) -> None:
    track = _track("Track A")
    search_provider = FakeSearchProvider(candidates_by_track_title={"Track A": []})
    unresolved_writer = FakeManifestWriter(return_path=tmp_path / "unresolved.yaml")
    use_case, _ = _make_use_case(
        tracks=[track],
        search_provider=search_provider,
        unresolved_writer=unresolved_writer,
    )

    options = AutomatedDownloadOptions(smart_search=True)
    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert len(unresolved_writer.calls) == 1
    assert summary.unresolved_manifest_path == tmp_path / "unresolved.yaml"


def test_failed_writer_is_called_when_at_least_one_track_failed(tmp_path: Path) -> None:
    track = _track("Track A")
    downloader = FakeTrackDownloader(fail_with=DownloadError("network error"))
    failed_writer = FakeManifestWriter(return_path=tmp_path / "failed.yaml")
    use_case, _ = _make_use_case(
        tracks=[track], downloader=downloader, failed_writer=failed_writer
    )

    summary = use_case.execute(tmp_path / "p.yaml", tmp_path, AutomatedDownloadOptions())

    assert len(failed_writer.calls) == 1
    assert summary.failed_manifest_path == tmp_path / "failed.yaml"


def test_writers_receive_full_results_list_not_pre_filtered(tmp_path: Path) -> None:
    tracks = [_track("Track A"), _track("Track B")]
    downloader = FakeTrackDownloader(fail_with=None)
    reporter = FakeDownloadReporter(overwrite_responses=[OverwriteDecision.SKIP])
    failed_writer = FakeManifestWriter()
    skipped_writer = FakeManifestWriter()
    use_case, fakes = _make_use_case(
        tracks=tracks,
        downloader=downloader,
        reporter=reporter,
        skipped_writer=skipped_writer,
        failed_writer=failed_writer,
    )

    output_dir = tmp_path
    downloader.resolve_target_path(tracks[0], output_dir).write_bytes(b"exists")

    summary = use_case.execute(tmp_path / "p.yaml", output_dir, AutomatedDownloadOptions())

    assert len(skipped_writer.calls) == 1
    _, _, results_passed = skipped_writer.calls[0]
    # A lista completa (2 resultados) é passada, não pré-filtrada pelo caso de uso.
    assert len(results_passed) == 2
    assert summary.downloaded_count == 1
    assert summary.skipped_count == 1


# --- Imutabilidade do AutomatedDownloadOptions não afeta o use case ---


def test_use_case_never_mutates_options(tmp_path: Path) -> None:
    options = AutomatedDownloadOptions(page_offset=0, page_size=1)
    use_case, _ = _make_use_case(tracks=[_track("A"), _track("B")])

    use_case.execute(tmp_path / "p.yaml", tmp_path, options)

    assert options.page_offset == 0
    assert options.page_size == 1


def test_use_case_module_never_imports_infrastructure_outside_type_checking() -> None:
    """Garante que `infrastructure/` só é referenciado sob `TYPE_CHECKING`.

    Percorre a AST do módulo e confirma que todo `import`/`from` que
    menciona `play_downloader.infrastructure` está aninhado dentro do bloco
    `if TYPE_CHECKING:` — nunca no nível do módulo em tempo de execução
    (regra de dependência de `docs/architecture.md` Seção 3).
    """
    import ast
    import inspect

    from play_downloader.application.automated_download import (
        automated_download_use_case as module,
    )

    tree = ast.parse(inspect.getsource(module))

    def _is_type_checking_guard(node: ast.If) -> bool:
        test = node.test
        return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
            isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
        )

    type_checking_import_nodes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and _is_type_checking_guard(node):
            for child in ast.walk(node):
                if isinstance(child, (ast.Import, ast.ImportFrom)):
                    type_checking_import_nodes.add(id(child))

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and "infrastructure" in node.module:
            assert id(node) in type_checking_import_nodes, (
                f"import de infrastructure fora de TYPE_CHECKING: {ast.dump(node)}"
            )
