"""Testes de `ManualDownloadOptions` (validação em `__post_init__`, BR-002, BR-022)."""

from __future__ import annotations

import dataclasses

import pytest

from play_downloader.application.manual_download.manual_download_options import (
    ManualDownloadOptions,
)
from play_downloader.domain.errors.invalid_options_error import InvalidOptionsError


# --- Construção válida ---


def test_should_create_options_with_all_defaults() -> None:
    options = ManualDownloadOptions()

    assert options.smart_search is False
    assert options.review_search is False
    assert options.overwrite is False
    assert options.candidate_count == 10


def test_should_create_options_with_explicit_valid_values() -> None:
    options = ManualDownloadOptions(
        smart_search=True,
        review_search=False,
        overwrite=True,
        candidate_count=5,
    )

    assert options.smart_search is True
    assert options.review_search is False
    assert options.overwrite is True
    assert options.candidate_count == 5


def test_should_allow_smart_search_true_with_review_search_true() -> None:
    options = ManualDownloadOptions(smart_search=True, review_search=True)

    assert options.smart_search is True
    assert options.review_search is True


def test_should_allow_smart_search_false_with_review_search_false() -> None:
    options = ManualDownloadOptions(smart_search=False, review_search=False)

    assert options.smart_search is False
    assert options.review_search is False


def test_candidate_count_default_is_ten() -> None:
    options = ManualDownloadOptions()

    assert options.candidate_count == 10


# --- review_search=True exige smart_search=True (BR-002) ---


def test_should_raise_invalid_options_error_when_review_search_without_smart_search() -> None:
    with pytest.raises(InvalidOptionsError):
        ManualDownloadOptions(review_search=True, smart_search=False)


def test_review_search_without_smart_search_error_message_mentions_br002() -> None:
    with pytest.raises(InvalidOptionsError) as exc_info:
        ManualDownloadOptions(review_search=True, smart_search=False)

    assert "BR-002" in str(exc_info.value)


def test_review_search_without_smart_search_error_message_is_not_empty() -> None:
    with pytest.raises(InvalidOptionsError) as exc_info:
        ManualDownloadOptions(review_search=True, smart_search=False)

    assert str(exc_info.value) != ""


def test_review_search_default_false_does_not_raise() -> None:
    # review_search defaults to False, smart_search defaults to False — combination is valid
    options = ManualDownloadOptions()

    assert options.review_search is False
    assert options.smart_search is False


# --- Ausência de page_size e page_offset (BR-022) ---


def test_should_not_have_page_size_field() -> None:
    field_names = {field.name for field in dataclasses.fields(ManualDownloadOptions)}

    assert "page_size" not in field_names


def test_should_not_have_page_offset_field() -> None:
    field_names = {field.name for field in dataclasses.fields(ManualDownloadOptions)}

    assert "page_offset" not in field_names


def test_should_have_exactly_four_fields() -> None:
    field_names = {field.name for field in dataclasses.fields(ManualDownloadOptions)}

    assert field_names == {
        "smart_search",
        "review_search",
        "overwrite",
        "candidate_count",
    }


# --- Imutabilidade (frozen + slots) ---


def test_should_be_immutable() -> None:
    options = ManualDownloadOptions()

    with pytest.raises(dataclasses.FrozenInstanceError):
        options.overwrite = True  # type: ignore[misc]


def test_should_use_slots_without_instance_dict() -> None:
    options = ManualDownloadOptions()

    assert not hasattr(options, "__dict__")


def test_should_be_frozen_dataclass() -> None:
    assert ManualDownloadOptions.__dataclass_params__.frozen is True  # type: ignore[attr-defined]


# --- InvalidOptionsError é DomainError (hierarquia) ---


def test_invalid_options_error_is_domain_error() -> None:
    from play_downloader.domain.errors.domain_error import DomainError

    with pytest.raises(DomainError):
        ManualDownloadOptions(review_search=True, smart_search=False)
