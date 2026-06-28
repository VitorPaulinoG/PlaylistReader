"""Testes de `AutomatedDownloadOptions` (validação em `__post_init__`, DA-04)."""

from __future__ import annotations

import dataclasses

import pytest

from play_downloader.application.automated_download.automated_download_options import (
    AutomatedDownloadOptions,
)
from play_downloader.domain.errors.invalid_options_error import InvalidOptionsError


# --- Construção válida ---


def test_should_create_options_with_all_defaults() -> None:
    options = AutomatedDownloadOptions()

    assert options.overwrite is False
    assert options.smart_search is False
    assert options.review_search is False
    assert options.candidate_count == 10
    assert options.page_size is None
    assert options.page_offset == 0


def test_should_create_options_with_explicit_valid_values() -> None:
    options = AutomatedDownloadOptions(
        overwrite=True,
        smart_search=True,
        review_search=False,
        candidate_count=5,
        page_size=20,
        page_offset=2,
    )

    assert options.overwrite is True
    assert options.smart_search is True
    assert options.review_search is False
    assert options.candidate_count == 5
    assert options.page_size == 20
    assert options.page_offset == 2


def test_should_allow_smart_search_true_with_review_search_true() -> None:
    options = AutomatedDownloadOptions(smart_search=True, review_search=True)

    assert options.smart_search is True
    assert options.review_search is True


def test_should_allow_smart_search_false_with_review_search_false() -> None:
    options = AutomatedDownloadOptions(smart_search=False, review_search=False)

    assert options.smart_search is False
    assert options.review_search is False


def test_should_allow_page_offset_zero() -> None:
    options = AutomatedDownloadOptions(page_offset=0)

    assert options.page_offset == 0


def test_should_allow_page_size_none() -> None:
    options = AutomatedDownloadOptions(page_size=None)

    assert options.page_size is None


def test_should_allow_page_size_positive() -> None:
    options = AutomatedDownloadOptions(page_size=1)

    assert options.page_size == 1


# --- review_search=True exige smart_search=True (BR-002) ---


def test_should_raise_invalid_options_error_when_review_search_without_smart_search() -> None:
    with pytest.raises(InvalidOptionsError):
        AutomatedDownloadOptions(review_search=True, smart_search=False)


def test_review_search_without_smart_search_error_message_mentions_dependency() -> None:
    with pytest.raises(InvalidOptionsError) as exc_info:
        AutomatedDownloadOptions(review_search=True, smart_search=False)

    assert "smart_search" in str(exc_info.value)


# --- page_offset negativo ---


def test_should_raise_invalid_options_error_when_page_offset_is_negative() -> None:
    with pytest.raises(InvalidOptionsError):
        AutomatedDownloadOptions(page_offset=-1)


def test_should_raise_invalid_options_error_when_page_offset_is_very_negative() -> None:
    with pytest.raises(InvalidOptionsError):
        AutomatedDownloadOptions(page_offset=-100)


# --- page_size <= 0 quando informado ---


def test_should_raise_invalid_options_error_when_page_size_is_zero() -> None:
    with pytest.raises(InvalidOptionsError):
        AutomatedDownloadOptions(page_size=0)


def test_should_raise_invalid_options_error_when_page_size_is_negative() -> None:
    with pytest.raises(InvalidOptionsError):
        AutomatedDownloadOptions(page_size=-5)


# --- Erro é DomainError (hierarquia) e mantém a mensagem ---


def test_invalid_options_error_is_raised_with_a_descriptive_message() -> None:
    with pytest.raises(InvalidOptionsError) as exc_info:
        AutomatedDownloadOptions(page_offset=-1)

    assert str(exc_info.value) != ""


# --- Imutabilidade (frozen + slots) ---


def test_should_be_immutable() -> None:
    options = AutomatedDownloadOptions()

    with pytest.raises(dataclasses.FrozenInstanceError):
        options.overwrite = True  # type: ignore[misc]


def test_should_use_slots_without_instance_dict() -> None:
    options = AutomatedDownloadOptions()

    assert not hasattr(options, "__dict__")


def test_should_have_exactly_six_fields() -> None:
    field_names = {field.name for field in dataclasses.fields(AutomatedDownloadOptions)}

    assert field_names == {
        "overwrite",
        "smart_search",
        "review_search",
        "candidate_count",
        "page_size",
        "page_offset",
    }
