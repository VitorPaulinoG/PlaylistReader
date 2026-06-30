"""Testes unitários de `ManualDownloadUseCase`.

Usa fakes leves (não `unittest.mock.Mock` genérico) para os 4 Ports
obrigatórios, configuráveis por cenário — padrão estabelecido em
`tests/application/automated_download/test_automated_download_use_case.py`.

Reutiliza `FakeDownloadReporter` de `tests/fakes/fake_download_reporter.py`
para os callbacks bloqueantes e notificações.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
)
from play_downloader.application.manual_download.manual_download_options import (
    ManualDownloadOptions,
)
from play_downloader.application.manual_download.manual_download_use_case import (
    MINIMUM_SCORE,
    ManualDownloadUseCase,
)
from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.domain.errors.search_resolution_error import SearchResolutionError
from play_downloader.infrastructure.downloaders.download_artifact import (
    DownloadArtifact,
)
from tests.fakes.fake_download_reporter import FakeDownloadReporter


# --- Fakes de Ports ---


@dataclass(slots=True)
class FakeMetadataWriter:
    written: list[tuple[Path, Track]] = field(default_factory=list)

    def write(self, filepath: Path, track: Track) -> None:
        self.written.append((filepath, track))


@dataclass(slots=True)
class FakeTrackDownloader:
    """Downloader fake configurável para ManualDownloadUseCase.

    Suporta `download_from_url` (usado em BR-020), além dos métodos
    `download` e `download_candidate`.
    `existing_targets` simula arquivos já existentes em disco para testes
    de overwrite, sem usar o filesystem real.
    """

    download_calls: list[tuple[Track, bool]] = field(default_factory=list)
    download_from_url_calls: list[tuple[Track, str, bool]] = field(default_factory=list)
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
        self.download_from_url_calls.append((track, url, overwrite))
        if self.fail_with is not None:
            raise self.fail_with
        target = self.resolve_target_path(track, output_dir)
        return DownloadArtifact(filepath=target, source_url=url)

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


@dataclass(slots=True)
class FakeSearchProvider:
    candidates: list[Candidate] = field(default_factory=list)
    ranked_candidates: list[Candidate] = field(default_factory=list)
    fail_with: SearchResolutionError | None = None
    search_calls: list[Track] = field(default_factory=list)

    def search_candidates(self, track: Track, candidate_count: int) -> list[Candidate]:
        self.search_calls.append(track)
        if self.fail_with is not None:
            raise self.fail_with
        return self.candidates

    def rank_candidates(
        self, track: Track, candidates: list[Candidate]
    ) -> list[Candidate]:
        return self.ranked_candidates if self.ranked_candidates else candidates


# --- Helpers ---


def _track(
    title: str = "Track A",
    artists: list[str] | None = None,
    source_url: str | None = None,
) -> Track:
    return Track(
        title=title,
        artists=artists if artists is not None else ["Artist A"],
        source_url=source_url,
    )


def _candidate(
    title: str = "Candidate", score: float = 0.0, url: str = "https://x"
) -> Candidate:
    return Candidate(title=title, url=url, channel="Channel", duration=120, score=score)


def _make_use_case(
    downloader: FakeTrackDownloader | None = None,
    metadata_writer: FakeMetadataWriter | None = None,
    search_provider: FakeSearchProvider | None = None,
    reporter: FakeDownloadReporter | None = None,
) -> tuple[ManualDownloadUseCase, dict]:
    downloader = downloader or FakeTrackDownloader()
    metadata_writer = metadata_writer or FakeMetadataWriter()
    search_provider = search_provider or FakeSearchProvider()
    reporter = reporter or FakeDownloadReporter()

    use_case = ManualDownloadUseCase(
        downloader=downloader,
        metadata_writer=metadata_writer,
        search_provider=search_provider,
        reporter=reporter,
    )
    fakes = {
        "downloader": downloader,
        "metadata_writer": metadata_writer,
        "search_provider": search_provider,
        "reporter": reporter,
    }
    return use_case, fakes


# --- BR-020: URL direta → download_from_url, sem busca ---


def test_source_url_calls_download_from_url_not_search(tmp_path: Path) -> None:
    track = _track(source_url="https://direct.url/video")
    use_case, fakes = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    downloader: FakeTrackDownloader = fakes["downloader"]
    search_provider: FakeSearchProvider = fakes["search_provider"]
    assert len(downloader.download_from_url_calls) == 1
    assert downloader.download_from_url_calls[0][1] == "https://direct.url/video"
    assert downloader.download_calls == []
    assert search_provider.search_calls == []
    assert summary.downloaded_count == 1


def test_source_url_does_not_consult_search_even_with_smart_search(
    tmp_path: Path,
) -> None:
    track = _track(source_url="https://direct.url/video")
    use_case, fakes = _make_use_case()

    # smart_search=True, mas source_url tem precedência (BR-020)
    options = ManualDownloadOptions(smart_search=True)
    summary = use_case.execute(track, tmp_path, options)

    search_provider: FakeSearchProvider = fakes["search_provider"]
    downloader: FakeTrackDownloader = fakes["downloader"]
    assert search_provider.search_calls == []
    assert len(downloader.download_from_url_calls) == 1
    assert summary.downloaded_count == 1


# --- Download simples (sem URL, smart_search=False) ---


def test_no_url_smart_search_false_calls_download(tmp_path: Path) -> None:
    track = _track()
    use_case, fakes = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    downloader: FakeTrackDownloader = fakes["downloader"]
    assert downloader.download_calls == [(track, False)]
    assert summary.downloaded_count == 1
    assert summary.results[0].status is DownloadStatus.DOWNLOADED


def test_execute_writes_metadata_after_successful_download(tmp_path: Path) -> None:
    track = _track()
    use_case, fakes = _make_use_case()

    use_case.execute(track, tmp_path, ManualDownloadOptions())

    metadata_writer: FakeMetadataWriter = fakes["metadata_writer"]
    assert len(metadata_writer.written) == 1
    assert metadata_writer.written[0][1] == track


# --- Notificações de reporter ---


def test_on_collection_started_called_with_display_title_and_total_one(
    tmp_path: Path,
) -> None:
    track = _track("My Song", artists=["Artist X"])
    use_case, fakes = _make_use_case()

    use_case.execute(track, tmp_path, ManualDownloadOptions())

    reporter: FakeDownloadReporter = fakes["reporter"]
    assert reporter.collection_started_calls == [(track.display_title, 1)]


def test_on_collection_finished_called_exactly_once(tmp_path: Path) -> None:
    track = _track()
    use_case, fakes = _make_use_case()

    use_case.execute(track, tmp_path, ManualDownloadOptions())

    reporter: FakeDownloadReporter = fakes["reporter"]
    assert len(reporter.collection_finished_calls) == 1


def test_on_track_started_called_with_index_one_and_total_one(tmp_path: Path) -> None:
    track = _track()
    use_case, fakes = _make_use_case()

    use_case.execute(track, tmp_path, ManualDownloadOptions())

    reporter: FakeDownloadReporter = fakes["reporter"]
    assert reporter.track_started_calls == [(1, 1, track)]


def test_on_track_downloaded_called_for_successful_download(tmp_path: Path) -> None:
    track = _track()
    use_case, fakes = _make_use_case()

    use_case.execute(track, tmp_path, ManualDownloadOptions())

    reporter: FakeDownloadReporter = fakes["reporter"]
    assert len(reporter.track_downloaded_calls) == 1
    assert reporter.track_downloaded_calls[0].status is DownloadStatus.DOWNLOADED


# --- DownloadSummary correto ---


def test_summary_total_tracks_is_always_one(tmp_path: Path) -> None:
    track = _track()
    use_case, _ = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.total_tracks == 1


def test_summary_is_download_summary_instance(tmp_path: Path) -> None:
    track = _track()
    use_case, _ = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert isinstance(summary, DownloadSummary)


def test_summary_label_equals_track_display_title(tmp_path: Path) -> None:
    track = _track("Bohemian Rhapsody", artists=["Queen"])
    use_case, _ = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.label == track.display_title


def test_summary_manifest_paths_are_always_none(tmp_path: Path) -> None:
    track = _track()
    use_case, _ = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.skipped_manifest_path is None
    assert summary.unresolved_manifest_path is None
    assert summary.failed_manifest_path is None


# --- DownloadError → FAILED ---


def test_download_error_marks_track_failed(tmp_path: Path) -> None:
    track = _track()
    downloader = FakeTrackDownloader(fail_with=DownloadError("yt-dlp failed"))
    use_case, fakes = _make_use_case(downloader=downloader)

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.failed_count == 1
    assert summary.results[0].status is DownloadStatus.FAILED
    assert "yt-dlp failed" in summary.results[0].error
    reporter: FakeDownloadReporter = fakes["reporter"]
    assert len(reporter.track_failed_calls) == 1


def test_search_resolution_error_marks_track_failed(tmp_path: Path) -> None:
    track = _track()
    search_provider = FakeSearchProvider(
        candidates=[_candidate(score=80.0)],
        fail_with=SearchResolutionError("boom"),
    )
    use_case, fakes = _make_use_case(search_provider=search_provider)

    options = ManualDownloadOptions(smart_search=True)
    summary = use_case.execute(track, tmp_path, options)

    assert summary.failed_count == 1
    assert summary.results[0].status is DownloadStatus.FAILED
    assert "boom" in summary.results[0].error


# --- Smart search sem revisão ---


def test_smart_search_without_review_downloads_best_candidate_above_minimum_score(
    tmp_path: Path,
) -> None:
    track = _track()
    good_candidate = _candidate("Good Match", score=MINIMUM_SCORE + 1, url="https://good")
    search_provider = FakeSearchProvider(
        candidates=[good_candidate],
        ranked_candidates=[good_candidate],
    )
    use_case, fakes = _make_use_case(search_provider=search_provider)

    options = ManualDownloadOptions(smart_search=True, review_search=False)
    summary = use_case.execute(track, tmp_path, options)

    downloader: FakeTrackDownloader = fakes["downloader"]
    assert summary.downloaded_count == 1
    assert downloader.download_candidate_calls == [(track, good_candidate, False)]


def test_smart_search_without_review_marks_unresolved_below_minimum_score(
    tmp_path: Path,
) -> None:
    track = _track()
    weak_candidate = _candidate("Weak Match", score=MINIMUM_SCORE - 1)
    search_provider = FakeSearchProvider(
        candidates=[weak_candidate],
        ranked_candidates=[weak_candidate],
    )
    use_case, fakes = _make_use_case(search_provider=search_provider)

    options = ManualDownloadOptions(smart_search=True, review_search=False)
    summary = use_case.execute(track, tmp_path, options)

    downloader: FakeTrackDownloader = fakes["downloader"]
    assert summary.unresolved_count == 1
    assert summary.results[0].status is DownloadStatus.UNRESOLVED
    assert downloader.download_candidate_calls == []


def test_smart_search_without_review_marks_unresolved_when_no_candidates(
    tmp_path: Path,
) -> None:
    track = _track()
    search_provider = FakeSearchProvider(candidates=[])
    use_case, _ = _make_use_case(search_provider=search_provider)

    options = ManualDownloadOptions(smart_search=True, review_search=False)
    summary = use_case.execute(track, tmp_path, options)

    assert summary.unresolved_count == 1
    assert summary.results[0].status is DownloadStatus.UNRESOLVED


# --- Smart search com revisão ---


def test_smart_search_with_review_downloads_on_download_action(tmp_path: Path) -> None:
    track = _track()
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates=[candidate],
        ranked_candidates=[candidate],
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.DOWNLOAD])
    use_case, fakes = _make_use_case(
        search_provider=search_provider, reporter=reporter
    )

    options = ManualDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(track, tmp_path, options)

    assert summary.downloaded_count == 1
    assert len(reporter.review_candidate_calls) == 1
    assert reporter.review_candidate_calls[0] == (track, 1, 1, candidate)


def test_smart_search_with_review_next_advances_to_second_candidate(
    tmp_path: Path,
) -> None:
    track = _track()
    first_candidate = _candidate("First", score=50.0, url="https://first")
    second_candidate = _candidate("Second", score=80.0, url="https://second")
    search_provider = FakeSearchProvider(
        candidates=[first_candidate, second_candidate],
        ranked_candidates=[first_candidate, second_candidate],
    )
    reporter = FakeDownloadReporter(
        review_responses=[ReviewAction.NEXT, ReviewAction.DOWNLOAD]
    )
    use_case, fakes = _make_use_case(
        search_provider=search_provider, reporter=reporter
    )

    options = ManualDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(track, tmp_path, options)

    downloader: FakeTrackDownloader = fakes["downloader"]
    assert summary.downloaded_count == 1
    assert len(reporter.review_candidate_calls) == 2
    assert downloader.download_candidate_calls == [(track, second_candidate, False)]


def test_smart_search_with_review_skip_marks_track_skipped_not_unresolved(
    tmp_path: Path,
) -> None:
    """ReviewAction.SKIP deve resultar em DownloadStatus.SKIPPED (AC-10)."""
    track = _track()
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates=[candidate],
        ranked_candidates=[candidate],
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.SKIP])
    use_case, fakes = _make_use_case(
        search_provider=search_provider, reporter=reporter
    )

    options = ManualDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(track, tmp_path, options)

    assert summary.skipped_count == 1
    assert summary.unresolved_count == 0
    assert summary.downloaded_count == 0
    downloader: FakeTrackDownloader = fakes["downloader"]
    assert downloader.download_candidate_calls == []
    reporter_fake: FakeDownloadReporter = fakes["reporter"]
    assert len(reporter_fake.track_skipped_calls) == 1


def test_smart_search_with_review_exhausting_all_candidates_marks_unresolved(
    tmp_path: Path,
) -> None:
    track = _track()
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates=[candidate],
        ranked_candidates=[candidate],
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.NEXT])
    use_case, _ = _make_use_case(
        search_provider=search_provider, reporter=reporter
    )

    options = ManualDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(track, tmp_path, options)

    assert summary.unresolved_count == 1
    assert summary.results[0].status is DownloadStatus.UNRESOLVED


def test_smart_search_with_review_abort_returns_empty_results_with_collection_finished(
    tmp_path: Path,
) -> None:
    """ReviewAction.ABORT → KeyboardInterrupt capturado em execute(); summary com results=[]."""
    track = _track()
    candidate = _candidate("Match", score=80.0)
    search_provider = FakeSearchProvider(
        candidates=[candidate],
        ranked_candidates=[candidate],
    )
    reporter = FakeDownloadReporter(review_responses=[ReviewAction.ABORT])
    use_case, fakes = _make_use_case(
        search_provider=search_provider, reporter=reporter
    )

    options = ManualDownloadOptions(smart_search=True, review_search=True)
    summary = use_case.execute(track, tmp_path, options)

    assert summary.results == []
    assert summary.total_tracks == 1
    assert summary.downloaded_count == 0
    reporter_fake: FakeDownloadReporter = fakes["reporter"]
    assert len(reporter_fake.collection_finished_calls) == 1


def test_keyboard_interrupt_during_on_track_started_returns_empty_results(
    tmp_path: Path,
) -> None:
    """KeyboardInterrupt de on_track_started capturado; on_collection_finished chamado."""

    class AbortingReporter(FakeDownloadReporter):
        def on_track_started(
            self, index: int, total_tracks: int, track: Track
        ) -> None:
            super().on_track_started(index, total_tracks, track)
            raise KeyboardInterrupt()

    track = _track()
    reporter = AbortingReporter()
    use_case, _ = _make_use_case(reporter=reporter)

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.results == []
    assert summary.total_tracks == 1
    assert len(reporter.collection_finished_calls) == 1


# --- Overwrite ---


def test_overwrite_conflict_calls_confirm_overwrite_and_replaces(tmp_path: Path) -> None:
    track = _track()
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter(overwrite_responses=[OverwriteDecision.REPLACE])
    use_case, _ = _make_use_case(downloader=downloader, reporter=reporter)

    target_path = downloader.resolve_target_path(track, tmp_path)
    target_path.write_bytes(b"already exists")

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert len(reporter.confirm_overwrite_calls) == 1
    assert reporter.confirm_overwrite_calls[0] == (track, target_path)
    assert downloader.download_calls == [(track, True)]
    assert summary.downloaded_count == 1


def test_overwrite_conflict_with_skip_marks_track_skipped(tmp_path: Path) -> None:
    track = _track()
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter(overwrite_responses=[OverwriteDecision.SKIP])
    use_case, _ = _make_use_case(downloader=downloader, reporter=reporter)

    downloader.resolve_target_path(track, tmp_path).write_bytes(b"exists")

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.skipped_count == 1
    assert summary.results[0].status is DownloadStatus.SKIPPED
    assert downloader.download_calls == []


def test_overwrite_conflict_with_replace_always_sets_always_replace_flag(
    tmp_path: Path,
) -> None:
    """REPLACE_ALWAYS seta always_replace=True internamente.

    Com uma única faixa, o efeito de always_replace (pular confirm_overwrite
    nas faixas seguintes) não é observável diretamente, mas verificamos que
    o download é feito com overwrite=True.
    """
    track = _track()
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter(
        overwrite_responses=[OverwriteDecision.REPLACE_ALWAYS]
    )
    use_case, _ = _make_use_case(downloader=downloader, reporter=reporter)

    downloader.resolve_target_path(track, tmp_path).write_bytes(b"exists")

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert len(reporter.confirm_overwrite_calls) == 1
    assert downloader.download_calls == [(track, True)]
    assert summary.downloaded_count == 1


def test_options_overwrite_true_never_calls_confirm_overwrite(tmp_path: Path) -> None:
    track = _track()
    downloader = FakeTrackDownloader()
    reporter = FakeDownloadReporter()
    use_case, _ = _make_use_case(downloader=downloader, reporter=reporter)

    downloader.resolve_target_path(track, tmp_path).write_bytes(b"exists")

    options = ManualDownloadOptions(overwrite=True)
    summary = use_case.execute(track, tmp_path, options)

    assert reporter.confirm_overwrite_calls == []
    assert downloader.download_calls == [(track, True)]
    assert summary.downloaded_count == 1


def test_no_conflict_when_target_does_not_exist_never_calls_confirm_overwrite(
    tmp_path: Path,
) -> None:
    track = _track()
    use_case, fakes = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    reporter: FakeDownloadReporter = fakes["reporter"]
    assert reporter.confirm_overwrite_calls == []
    assert summary.downloaded_count == 1


# --- Artifact especial (skipped / filepath=None) ---


def test_artifact_skipped_marks_track_skipped(tmp_path: Path) -> None:
    track = _track()

    class SkippingDownloader(FakeTrackDownloader):
        def download(
            self, track: Track, output_dir: Path, overwrite: bool = False
        ) -> DownloadArtifact:
            target = self.resolve_target_path(track, output_dir)
            return DownloadArtifact(filepath=target, skipped=True)

    downloader = SkippingDownloader()
    use_case, _ = _make_use_case(downloader=downloader)

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.skipped_count == 1
    assert summary.results[0].status is DownloadStatus.SKIPPED


def test_artifact_with_no_filepath_marks_track_unresolved(tmp_path: Path) -> None:
    track = _track()

    class UnresolvingDownloader(FakeTrackDownloader):
        def download(
            self, track: Track, output_dir: Path, overwrite: bool = False
        ) -> DownloadArtifact:
            return DownloadArtifact(filepath=None, source_url="No suitable video found.")

    downloader = UnresolvingDownloader()
    use_case, _ = _make_use_case(downloader=downloader)

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.unresolved_count == 1
    assert summary.results[0].error == "No suitable video found."


# --- Contadores do DownloadSummary (exatamente um não-zero por cenário) ---


def test_summary_exactly_one_nonzero_counter_on_downloaded(tmp_path: Path) -> None:
    track = _track()
    use_case, _ = _make_use_case()

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.downloaded_count == 1
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 0
    assert summary.failed_count == 0


def test_summary_exactly_one_nonzero_counter_on_failed(tmp_path: Path) -> None:
    track = _track()
    downloader = FakeTrackDownloader(fail_with=DownloadError("error"))
    use_case, _ = _make_use_case(downloader=downloader)

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions())

    assert summary.downloaded_count == 0
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 0
    assert summary.failed_count == 1


def test_summary_exactly_one_nonzero_counter_on_unresolved(tmp_path: Path) -> None:
    track = _track()
    search_provider = FakeSearchProvider(candidates=[])
    use_case, _ = _make_use_case(search_provider=search_provider)

    summary = use_case.execute(track, tmp_path, ManualDownloadOptions(smart_search=True))

    assert summary.downloaded_count == 0
    assert summary.skipped_count == 0
    assert summary.unresolved_count == 1
    assert summary.failed_count == 0


# --- Import de Infrastructure protegido por TYPE_CHECKING ---


def test_use_case_module_never_imports_infrastructure_outside_type_checking() -> None:
    """Garante que `infrastructure/` só é referenciado sob `TYPE_CHECKING`."""
    import ast
    import inspect

    from play_downloader.application.manual_download import (
        manual_download_use_case as module,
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
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and "infrastructure" in node.module
        ):
            assert id(node) in type_checking_import_nodes, (
                f"import de infrastructure fora de TYPE_CHECKING: {ast.dump(node)}"
            )
