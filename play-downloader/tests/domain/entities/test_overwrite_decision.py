"""Testes do Enum `OverwriteDecision`."""

from __future__ import annotations

from play_downloader.domain.entities.overwrite_decision import OverwriteDecision


def test_should_have_exactly_three_members() -> None:
    assert len(OverwriteDecision) == 3


def test_should_have_replace_member_with_expected_value() -> None:
    assert OverwriteDecision.REPLACE.value == "replace"


def test_should_have_skip_member_with_expected_value() -> None:
    assert OverwriteDecision.SKIP.value == "skip"


def test_should_have_replace_always_member_with_expected_value() -> None:
    assert OverwriteDecision.REPLACE_ALWAYS.value == "replace_always"


def test_should_resolve_member_from_string_value() -> None:
    assert OverwriteDecision("replace") is OverwriteDecision.REPLACE
    assert OverwriteDecision("skip") is OverwriteDecision.SKIP
    assert OverwriteDecision("replace_always") is OverwriteDecision.REPLACE_ALWAYS
