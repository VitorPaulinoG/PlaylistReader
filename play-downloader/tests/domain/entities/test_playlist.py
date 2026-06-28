"""Testes da Entity `Playlist`."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from play_downloader.domain.entities.playlist import Playlist
from play_downloader.domain.entities.track import Track


def test_should_create_playlist_with_tracks() -> None:
    tracks = [
        Track(title="Africa", artists=["Toto"]),
        Track(title="Bohemian Rhapsody", artists=["Queen"]),
    ]
    source_path = Path("/tmp/playlist.yaml")

    playlist = Playlist(name="My Playlist", tracks=tracks, source_path=source_path)

    assert playlist.name == "My Playlist"
    assert playlist.tracks == tracks
    assert playlist.source_path == source_path


def test_should_accept_empty_tracks_list_without_error() -> None:
    playlist = Playlist(name="Empty Playlist", tracks=[], source_path=Path("/tmp/empty.yaml"))

    assert playlist.tracks == []


def test_should_be_immutable() -> None:
    playlist = Playlist(name="My Playlist", tracks=[], source_path=Path("/tmp/playlist.yaml"))

    with pytest.raises(dataclasses.FrozenInstanceError):
        playlist.name = "Another Name"  # type: ignore[misc]


def test_should_use_slots_without_instance_dict() -> None:
    playlist = Playlist(name="My Playlist", tracks=[], source_path=Path("/tmp/playlist.yaml"))

    assert not hasattr(playlist, "__dict__")
