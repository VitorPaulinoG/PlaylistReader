"""Testes dos ViewModels de tradução Entity -> dict (task-022).

Cobre os 5 ViewModels (`TrackViewModel.from_track`/`from_result`,
`CandidateViewModel.from_candidate`, `OverwriteViewModel.from_track`,
`SummaryViewModel.from_summary`), validando que cada um retorna apenas
`dict` com valores de tipos primitivos JSON-serializáveis (nunca um `Enum`
ou `Path` cru), incluindo casos completos e casos com campos opcionais
ausentes.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
)
from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.track import Track
from play_downloader.ui.api.view_models.candidate_view_model import (
    CandidateViewModel,
)
from play_downloader.ui.api.view_models.overwrite_view_model import (
    OverwriteViewModel,
)
from play_downloader.ui.api.view_models.summary_view_model import SummaryViewModel
from play_downloader.ui.api.view_models.track_view_model import TrackViewModel


class TestTrackViewModelFromTrack:
    def test_from_track_with_full_fields_returns_json_serializable_dict(self) -> None:
        track = Track(
            title="Bohemian Rhapsody",
            artists=["Queen", "Freddie Mercury"],
            album="A Night at the Opera",
            position=3,
        )

        payload = TrackViewModel.from_track(track, index=2, total_tracks=10)

        assert payload == {
            "title": "Bohemian Rhapsody",
            "artists": ["Queen", "Freddie Mercury"],
            "album": "A Night at the Opera",
            "position": 3,
            "index": 2,
            "total_tracks": 10,
        }
        json.dumps(payload)

    def test_from_track_with_optional_fields_absent_returns_none(self) -> None:
        track = Track(title="Unknown Song", artists=[])

        payload = TrackViewModel.from_track(track, index=0, total_tracks=1)

        assert payload["album"] is None
        assert payload["position"] is None
        assert payload["artists"] == []
        json.dumps(payload)


class TestTrackViewModelFromResult:
    def test_from_result_downloaded_serializes_status_value_and_path_as_str(
        self,
    ) -> None:
        track = Track(title="Imagine", artists=["John Lennon"], album="Imagine", position=1)
        result = DownloadResult(
            track=track,
            status=DownloadStatus.DOWNLOADED,
            output_path=Path("/music/Imagine.mp3"),
        )

        payload = TrackViewModel.from_result(result, index=0, total_tracks=1)

        assert payload["status"] == "downloaded"
        assert isinstance(payload["status"], str)
        assert payload["output_path"] == "/music/Imagine.mp3"
        assert isinstance(payload["output_path"], str)
        assert payload["error"] is None
        json.dumps(payload)

    def test_from_result_failed_with_no_output_path_returns_none_and_error_string(
        self,
    ) -> None:
        track = Track(title="Lost Track", artists=[])
        result = DownloadResult(
            track=track,
            status=DownloadStatus.FAILED,
            output_path=None,
            error="yt-dlp exited with code 1",
        )

        payload = TrackViewModel.from_result(result, index=4, total_tracks=5)

        assert payload["status"] == "failed"
        assert payload["output_path"] is None
        assert payload["error"] == "yt-dlp exited with code 1"
        json.dumps(payload)

    @pytest.mark.parametrize(
        "status",
        [
            DownloadStatus.SKIPPED,
            DownloadStatus.UNRESOLVED,
        ],
    )
    def test_from_result_never_leaks_enum_object(self, status: DownloadStatus) -> None:
        track = Track(title="Some Track", artists=["Someone"])
        result = DownloadResult(track=track, status=status)

        payload = TrackViewModel.from_result(result, index=0, total_tracks=1)

        assert payload["status"] == status.value
        assert not isinstance(payload["status"], DownloadStatus)


class TestCandidateViewModel:
    def test_from_candidate_with_full_fields_formats_duration_as_mm_ss(self) -> None:
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="John Lennon - Imagine (Official Video)",
            url="https://www.youtube.com/watch?v=abc123",
            channel="John Lennon",
            duration=185,
            score=87.5,
            reasons=["title_exact_match", "official_term_bonus"],
        )

        payload = CandidateViewModel.from_candidate(
            track, candidate_index=1, total_candidates=5, candidate=candidate
        )

        assert payload == {
            "track_title": "Imagine - John Lennon",
            "track_artists": ["John Lennon"],
            "candidate_index": 1,
            "total_candidates": 5,
            "title": "John Lennon - Imagine (Official Video)",
            "url": "https://www.youtube.com/watch?v=abc123",
            "channel": "John Lennon",
            "duration_formatted": "3:05",
            "score": 87.5,
            "reasons": ["title_exact_match", "official_term_bonus"],
        }
        json.dumps(payload)

    def test_from_candidate_with_no_artists_uses_title_only(self) -> None:
        track = Track(title="Solo Track", artists=[])
        candidate = Candidate(
            title="Some Candidate",
            url="https://www.youtube.com/watch?v=xyz",
            channel="Some Channel",
            duration=0,
        )

        payload = CandidateViewModel.from_candidate(
            track, candidate_index=0, total_candidates=1, candidate=candidate
        )

        assert payload["track_title"] == "Solo Track"
        assert payload["duration_formatted"] == "0:00"
        assert payload["score"] == 0.0
        assert payload["reasons"] == []
        json.dumps(payload)

    def test_from_candidate_with_duration_none_formats_as_unknown(self) -> None:
        track = Track(title="Mystery Track", artists=["Mystery Artist"])
        candidate = Candidate(
            title="Mystery Candidate",
            url="https://www.youtube.com/watch?v=def456",
            channel="Mystery Channel",
            duration=None,  # type: ignore[arg-type]
        )

        payload = CandidateViewModel.from_candidate(
            track, candidate_index=2, total_candidates=3, candidate=candidate
        )

        assert payload["duration_formatted"] == "Desconhecida"
        json.dumps(payload)


class TestOverwriteViewModel:
    def test_from_track_serializes_existing_path_as_str(self) -> None:
        track = Track(title="Hey Jude", artists=["The Beatles"], album="Hey Jude")
        existing_path = Path("/music/output/Hey Jude.mp3")

        payload = OverwriteViewModel.from_track(track, existing_path)

        assert payload == {
            "track_title": "Hey Jude - The Beatles",
            "existing_path": "/music/output/Hey Jude.mp3",
        }
        assert isinstance(payload["existing_path"], str)
        json.dumps(payload)

    def test_from_track_with_no_artists_uses_title_only(self) -> None:
        track = Track(title="Untitled", artists=[])
        existing_path = Path("/tmp/Untitled.mp3")

        payload = OverwriteViewModel.from_track(track, existing_path)

        assert payload["track_title"] == "Untitled"
        json.dumps(payload)


class TestSummaryViewModel:
    def test_from_summary_with_full_counters_returns_json_serializable_dict(
        self,
    ) -> None:
        track = Track(title="Track 1", artists=["Artist 1"])
        result = DownloadResult(track=track, status=DownloadStatus.DOWNLOADED)
        summary = DownloadSummary(
            label="My Playlist",
            total_tracks=4,
            downloaded_count=1,
            skipped_count=1,
            unresolved_count=1,
            failed_count=1,
            results=[result],
            skipped_manifest_path=Path("/out/.play-downloader/skipped/my-playlist-001.skipped.yaml"),
            unresolved_manifest_path=None,
            failed_manifest_path=None,
        )

        payload = SummaryViewModel.from_summary(summary)

        assert payload == {
            "label": "My Playlist",
            "total_tracks": 4,
            "downloaded_count": 1,
            "skipped_count": 1,
            "unresolved_count": 1,
            "failed_count": 1,
        }
        json.dumps(payload)

    def test_from_summary_with_no_failures_returns_zero_counters(self) -> None:
        summary = DownloadSummary(
            label="Empty Run",
            total_tracks=0,
            downloaded_count=0,
            skipped_count=0,
            unresolved_count=0,
            failed_count=0,
            results=[],
        )

        payload = SummaryViewModel.from_summary(summary)

        assert payload["total_tracks"] == 0
        assert payload["downloaded_count"] == 0
        assert "results" not in payload
        assert "skipped_manifest_path" not in payload
        json.dumps(payload)
