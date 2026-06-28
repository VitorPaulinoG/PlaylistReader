"""Testes da Entity `DownloadResult` e do Enum `DownloadStatus`."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.track import Track


def _track() -> Track:
    return Track(title="Africa", artists=["Toto"])


def test_should_have_exactly_four_download_status_members() -> None:
    assert len(DownloadStatus) == 4


def test_should_have_downloaded_member_with_expected_value() -> None:
    assert DownloadStatus.DOWNLOADED.value == "downloaded"


def test_should_have_skipped_member_with_expected_value() -> None:
    assert DownloadStatus.SKIPPED.value == "skipped"


def test_should_have_unresolved_member_with_expected_value() -> None:
    assert DownloadStatus.UNRESOLVED.value == "unresolved"


def test_should_have_failed_member_with_expected_value() -> None:
    assert DownloadStatus.FAILED.value == "failed"


def test_should_resolve_download_status_member_from_string_value() -> None:
    assert DownloadStatus("downloaded") is DownloadStatus.DOWNLOADED
    assert DownloadStatus("skipped") is DownloadStatus.SKIPPED
    assert DownloadStatus("unresolved") is DownloadStatus.UNRESOLVED
    assert DownloadStatus("failed") is DownloadStatus.FAILED


def test_should_create_download_result_with_downloaded_status() -> None:
    track = _track()
    output_path = Path("/tmp/output/Africa - Toto.mp3")

    result = DownloadResult(
        track=track,
        status=DownloadStatus.DOWNLOADED,
        output_path=output_path,
    )

    assert result.track is track
    assert result.status is DownloadStatus.DOWNLOADED
    assert result.output_path == output_path
    assert result.error is None


def test_should_create_download_result_with_skipped_status() -> None:
    track = _track()

    result = DownloadResult(track=track, status=DownloadStatus.SKIPPED)

    assert result.status is DownloadStatus.SKIPPED
    assert result.output_path is None
    assert result.error is None


def test_should_create_download_result_with_unresolved_status() -> None:
    track = _track()

    result = DownloadResult(track=track, status=DownloadStatus.UNRESOLVED)

    assert result.status is DownloadStatus.UNRESOLVED
    assert result.output_path is None
    assert result.error is None


def test_should_create_download_result_with_failed_status_and_error_message() -> None:
    track = _track()

    result = DownloadResult(
        track=track,
        status=DownloadStatus.FAILED,
        error="yt-dlp exited with code 1",
    )

    assert result.status is DownloadStatus.FAILED
    assert result.output_path is None
    assert result.error == "yt-dlp exited with code 1"


def test_should_default_output_path_and_error_to_none() -> None:
    track = _track()

    result = DownloadResult(track=track, status=DownloadStatus.DOWNLOADED)

    assert result.output_path is None
    assert result.error is None


def test_should_be_immutable() -> None:
    result = DownloadResult(track=_track(), status=DownloadStatus.DOWNLOADED)

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.status = DownloadStatus.FAILED  # type: ignore[misc]


def test_should_use_slots_without_instance_dict() -> None:
    result = DownloadResult(track=_track(), status=DownloadStatus.DOWNLOADED)

    assert not hasattr(result, "__dict__")
