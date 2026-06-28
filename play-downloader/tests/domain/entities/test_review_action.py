"""Testes do Enum `ReviewAction`."""

from __future__ import annotations

from play_downloader.domain.entities.review_action import ReviewAction


def test_should_have_exactly_four_members() -> None:
    assert len(ReviewAction) == 4


def test_should_have_download_member_with_expected_value() -> None:
    assert ReviewAction.DOWNLOAD.value == "download"


def test_should_have_next_member_with_expected_value() -> None:
    assert ReviewAction.NEXT.value == "next"


def test_should_have_skip_member_with_expected_value() -> None:
    assert ReviewAction.SKIP.value == "skip"


def test_should_have_abort_member_with_expected_value() -> None:
    assert ReviewAction.ABORT.value == "abort"


def test_should_resolve_member_from_string_value() -> None:
    assert ReviewAction("download") is ReviewAction.DOWNLOAD
    assert ReviewAction("next") is ReviewAction.NEXT
    assert ReviewAction("skip") is ReviewAction.SKIP
    assert ReviewAction("abort") is ReviewAction.ABORT
