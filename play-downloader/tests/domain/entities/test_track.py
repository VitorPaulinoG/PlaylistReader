"""Testes da Entity `Track`."""

from __future__ import annotations

import dataclasses

import pytest

from play_downloader.domain.entities.track import Track


def test_should_create_track_with_only_required_fields() -> None:
    track = Track(title="Bohemian Rhapsody", artists=["Queen"])

    assert track.title == "Bohemian Rhapsody"
    assert track.artists == ["Queen"]
    assert track.album is None
    assert track.position is None
    assert track.source_url is None


def test_should_create_track_with_all_fields() -> None:
    track = Track(
        title="Bohemian Rhapsody",
        artists=["Queen"],
        album="A Night at the Opera",
        position=11,
        source_url="https://youtube.com/watch?v=fJ9rUzIMcZQ",
    )

    assert track.album == "A Night at the Opera"
    assert track.position == 11
    assert track.source_url == "https://youtube.com/watch?v=fJ9rUzIMcZQ"


def test_should_create_track_with_default_empty_artists_list() -> None:
    track = Track(title="Untitled")

    assert track.artists == []


def test_should_be_immutable() -> None:
    track = Track(title="Bohemian Rhapsody", artists=["Queen"])

    with pytest.raises(dataclasses.FrozenInstanceError):
        track.title = "Another Title"  # type: ignore[misc]


def test_should_use_slots_without_instance_dict() -> None:
    track = Track(title="Bohemian Rhapsody", artists=["Queen"])

    assert not hasattr(track, "__dict__")


def test_should_return_first_artist_when_artists_present() -> None:
    track = Track(title="Africa", artists=["Toto", "Other Artist"])

    assert track.first_artist == "Toto"


def test_should_return_none_first_artist_when_no_artists() -> None:
    track = Track(title="Untitled", artists=[])

    assert track.first_artist is None


def test_should_combine_title_and_first_artist_in_display_title_when_artist_present() -> None:
    track = Track(title="Africa", artists=["Toto"])

    assert track.display_title == "Africa - Toto"


def test_should_return_only_title_in_display_title_when_no_artists() -> None:
    track = Track(title="Africa", artists=[])

    assert track.display_title == "Africa"


def test_search_terms_should_include_title_artist_and_album_when_all_present() -> None:
    track = Track(title="Africa", artists=["Toto"], album="Toto IV")

    assert track.search_terms() == ["Africa", "Toto", "Toto IV"]


def test_search_terms_should_include_only_title_when_no_artists_and_no_album() -> None:
    track = Track(title="Africa", artists=[], album=None)

    assert track.search_terms() == ["Africa"]


def test_search_terms_should_include_title_and_artist_when_no_album() -> None:
    track = Track(title="Africa", artists=["Toto"], album=None)

    assert track.search_terms() == ["Africa", "Toto"]


def test_search_terms_should_include_title_and_album_when_no_artists() -> None:
    track = Track(title="Africa", artists=[], album="Toto IV")

    assert track.search_terms() == ["Africa", "Toto IV"]


def test_search_terms_should_ignore_empty_string_album() -> None:
    track = Track(title="Africa", artists=["Toto"], album="")

    assert track.search_terms() == ["Africa", "Toto"]
