"""Testes de `ManifestWriter` e dos writers de relatório (skipped/unresolved/failed).

Usa `tmp_path` real do pytest, sem mockar `yaml.safe_dump` - os testes leem
de volta o YAML gerado com `yaml.safe_load` para validar o conteúdo.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.track import Track
from play_downloader.infrastructure.writers.failed_tracks_writer import FailedTracksWriter
from play_downloader.infrastructure.writers.manifest_writer import ManifestWriter
from play_downloader.infrastructure.writers.skipped_tracks_writer import SkippedTracksWriter
from play_downloader.infrastructure.writers.unresolved_tracks_writer import UnresolvedTracksWriter


def _track(title: str) -> Track:
    return Track(title=title, artists=["Some Artist"], album="Some Album", position=1)


class TestManifestWriter:
    def test_write_returns_none_and_creates_nothing_when_tracks_is_empty(self, tmp_path: Path) -> None:
        result = ManifestWriter().write(tmp_path, "My Playlist", [], "skipped")

        assert result is None
        assert not (tmp_path / ".play-downloader").exists()

    def test_write_creates_manifest_yaml_under_play_downloader_directory(self, tmp_path: Path) -> None:
        tracks = [_track("Track One"), _track("Track Two")]

        result = ManifestWriter().write(tmp_path, "My Playlist", tracks, "skipped")

        assert result is not None
        assert result.parent == tmp_path / ".play-downloader" / "skipped"
        assert result.name == "My Playlist-001.skipped.yaml"
        assert result.exists()

    def test_write_serializes_track_fields_in_english_keys(self, tmp_path: Path) -> None:
        tracks = [
            Track(
                title="Hey Jude",
                artists=["The Beatles"],
                album="Hey Jude",
                position=1,
                source_url="https://example.com/hey-jude",
            )
        ]

        result = ManifestWriter().write(tmp_path, "Beatles", tracks, "failed")

        payload = yaml.safe_load(result.read_text(encoding="utf-8"))
        assert payload == {
            "playlist": {
                "name": "Beatles",
                "tracks": [
                    {
                        "title": "Hey Jude",
                        "artists": ["The Beatles"],
                        "album": "Hey Jude",
                        "position": 1,
                        "source_url": "https://example.com/hey-jude",
                    }
                ],
            }
        }

    def test_write_increments_numeric_suffix_when_manifest_already_exists(self, tmp_path: Path) -> None:
        writer = ManifestWriter()
        tracks = [_track("Track One")]

        first = writer.write(tmp_path, "My Playlist", tracks, "unresolved")
        second = writer.write(tmp_path, "My Playlist", tracks, "unresolved")
        third = writer.write(tmp_path, "My Playlist", tracks, "unresolved")

        assert first.name == "My Playlist-001.unresolved.yaml"
        assert second.name == "My Playlist-002.unresolved.yaml"
        assert third.name == "My Playlist-003.unresolved.yaml"

    def test_write_sanitizes_forbidden_filename_characters_in_playlist_name(self, tmp_path: Path) -> None:
        tracks = [_track("Track One")]

        result = ManifestWriter().write(tmp_path, 'My:Play/list?*"<>|', tracks, "failed")

        assert result.name == "MyPlaylist-001.failed.yaml"

    def test_write_uses_default_stem_when_sanitized_name_is_empty(self, tmp_path: Path) -> None:
        tracks = [_track("Track One")]

        result = ManifestWriter().write(tmp_path, '   ', tracks, "failed")

        assert result.name == "playlist-001.failed.yaml"


class TestSkippedTracksWriter:
    def test_write_returns_none_when_no_skipped_results(self, tmp_path: Path) -> None:
        results = [
            DownloadResult(track=_track("A"), status=DownloadStatus.DOWNLOADED),
            DownloadResult(track=_track("B"), status=DownloadStatus.FAILED, error="boom"),
        ]

        result = SkippedTracksWriter().write(tmp_path, "My Playlist", results)

        assert result is None
        assert not (tmp_path / ".play-downloader").exists()

    def test_write_filters_only_skipped_results(self, tmp_path: Path) -> None:
        skipped_track = _track("Skipped Track")
        results = [
            DownloadResult(track=_track("Downloaded"), status=DownloadStatus.DOWNLOADED),
            DownloadResult(track=skipped_track, status=DownloadStatus.SKIPPED),
            DownloadResult(track=_track("Failed"), status=DownloadStatus.FAILED, error="boom"),
        ]

        result = SkippedTracksWriter().write(tmp_path, "My Playlist", results)

        assert result is not None
        assert result.parent.name == "skipped"
        payload = yaml.safe_load(result.read_text(encoding="utf-8"))
        assert len(payload["playlist"]["tracks"]) == 1
        assert payload["playlist"]["tracks"][0]["title"] == "Skipped Track"


class TestUnresolvedTracksWriter:
    def test_write_returns_none_when_no_unresolved_results(self, tmp_path: Path) -> None:
        results = [DownloadResult(track=_track("A"), status=DownloadStatus.DOWNLOADED)]

        result = UnresolvedTracksWriter().write(tmp_path, "My Playlist", results)

        assert result is None

    def test_write_filters_only_unresolved_results(self, tmp_path: Path) -> None:
        unresolved_track = _track("Unresolved Track")
        results = [
            DownloadResult(track=_track("Downloaded"), status=DownloadStatus.DOWNLOADED),
            DownloadResult(track=unresolved_track, status=DownloadStatus.UNRESOLVED),
        ]

        result = UnresolvedTracksWriter().write(tmp_path, "My Playlist", results)

        assert result is not None
        assert result.parent.name == "unresolved"
        payload = yaml.safe_load(result.read_text(encoding="utf-8"))
        assert len(payload["playlist"]["tracks"]) == 1
        assert payload["playlist"]["tracks"][0]["title"] == "Unresolved Track"


class TestFailedTracksWriter:
    def test_write_returns_none_when_no_failed_results(self, tmp_path: Path) -> None:
        results = [DownloadResult(track=_track("A"), status=DownloadStatus.DOWNLOADED)]

        result = FailedTracksWriter().write(tmp_path, "My Playlist", results)

        assert result is None

    def test_write_filters_only_failed_results(self, tmp_path: Path) -> None:
        failed_track = _track("Failed Track")
        results = [
            DownloadResult(track=_track("Downloaded"), status=DownloadStatus.DOWNLOADED),
            DownloadResult(track=failed_track, status=DownloadStatus.FAILED, error="network error"),
        ]

        result = FailedTracksWriter().write(tmp_path, "My Playlist", results)

        assert result is not None
        assert result.parent.name == "failed"
        payload = yaml.safe_load(result.read_text(encoding="utf-8"))
        assert len(payload["playlist"]["tracks"]) == 1
        assert payload["playlist"]["tracks"][0]["title"] == "Failed Track"
