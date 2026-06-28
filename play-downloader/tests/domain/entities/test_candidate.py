"""Testes da Entity `Candidate`."""

from __future__ import annotations

import dataclasses

import pytest

from play_downloader.domain.entities.candidate import Candidate


def test_should_create_candidate_with_only_required_fields() -> None:
    candidate = Candidate(
        title="Africa (Official Video)",
        url="https://youtube.com/watch?v=FTQbiNvZqaY",
        channel="Toto",
        duration=295,
    )

    assert candidate.title == "Africa (Official Video)"
    assert candidate.url == "https://youtube.com/watch?v=FTQbiNvZqaY"
    assert candidate.channel == "Toto"
    assert candidate.duration == 295


def test_should_default_score_to_zero() -> None:
    candidate = Candidate(
        title="Africa",
        url="https://youtube.com/watch?v=FTQbiNvZqaY",
        channel="Toto",
        duration=295,
    )

    assert candidate.score == 0.0


def test_should_default_reasons_to_empty_list() -> None:
    candidate = Candidate(
        title="Africa",
        url="https://youtube.com/watch?v=FTQbiNvZqaY",
        channel="Toto",
        duration=295,
    )

    assert candidate.reasons == []


def test_should_create_candidate_with_score_and_reasons_explicit() -> None:
    candidate = Candidate(
        title="Africa",
        url="https://youtube.com/watch?v=FTQbiNvZqaY",
        channel="Toto",
        duration=295,
        score=87.5,
        reasons=["exact title match", "official channel"],
    )

    assert candidate.score == 87.5
    assert candidate.reasons == ["exact title match", "official channel"]


def test_should_not_share_default_reasons_list_between_instances() -> None:
    first = Candidate(title="A", url="u1", channel="c1", duration=10)
    second = Candidate(title="B", url="u2", channel="c2", duration=20)

    assert first.reasons is not second.reasons


def test_should_be_immutable() -> None:
    candidate = Candidate(
        title="Africa",
        url="https://youtube.com/watch?v=FTQbiNvZqaY",
        channel="Toto",
        duration=295,
    )

    with pytest.raises(dataclasses.FrozenInstanceError):
        candidate.score = 100.0  # type: ignore[misc]


def test_should_use_slots_without_instance_dict() -> None:
    candidate = Candidate(
        title="Africa",
        url="https://youtube.com/watch?v=FTQbiNvZqaY",
        channel="Toto",
        duration=295,
    )

    assert not hasattr(candidate, "__dict__")
