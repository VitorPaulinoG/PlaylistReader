"""Testes da Entity `ReviewResult`."""

from __future__ import annotations

import dataclasses

import pytest

from play_downloader.domain.entities.review_result import ReviewResult
from play_downloader.domain.entities.track import Track


def _track() -> Track:
    return Track(title="Africa", artists=["Toto"])


def test_should_create_review_result_with_found_true() -> None:
    track = _track()

    result = ReviewResult(track=track, found=True)

    assert result.track is track
    assert result.found is True


def test_should_create_review_result_with_found_false() -> None:
    track = _track()

    result = ReviewResult(track=track, found=False)

    assert result.track is track
    assert result.found is False


def test_should_be_immutable() -> None:
    result = ReviewResult(track=_track(), found=True)

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.found = False  # type: ignore[misc]


def test_should_use_slots_without_instance_dict() -> None:
    result = ReviewResult(track=_track(), found=True)

    assert not hasattr(result, "__dict__")
