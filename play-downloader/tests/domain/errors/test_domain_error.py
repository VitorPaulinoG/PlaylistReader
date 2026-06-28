"""Testes da hierarquia de erros de domínio (`play_downloader.domain.errors`)."""

import pytest

from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.domain.errors.invalid_options_error import InvalidOptionsError
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError
from play_downloader.domain.errors.search_resolution_error import SearchResolutionError

ALL_SUBCLASSES = (
    DownloadError,
    SearchResolutionError,
    PlaylistParseError,
    InvalidOptionsError,
)


# --- DomainError (classe base) ---


def test_domain_error_is_a_subclass_of_exception() -> None:
    assert issubclass(DomainError, Exception)


def test_domain_error_is_raisable_and_catchable_with_message() -> None:
    with pytest.raises(DomainError) as exc_info:
        raise DomainError("erro generico de dominio")

    assert str(exc_info.value) == "erro generico de dominio"


def test_domain_error_can_be_instantiated_without_arguments() -> None:
    error = DomainError()

    assert isinstance(error, Exception)


# --- Hierarquia comum das 4 subclasses ---


@pytest.mark.parametrize("error_class", ALL_SUBCLASSES)
def test_subclass_inherits_from_domain_error(error_class: type[DomainError]) -> None:
    assert issubclass(error_class, DomainError)


@pytest.mark.parametrize("error_class", ALL_SUBCLASSES)
def test_subclass_inherits_from_exception(error_class: type[DomainError]) -> None:
    assert issubclass(error_class, Exception)


@pytest.mark.parametrize("error_class", ALL_SUBCLASSES)
def test_subclass_instance_is_a_domain_error_and_exception_when_raised(
    error_class: type[DomainError],
) -> None:
    with pytest.raises(DomainError) as exc_info:
        raise error_class("mensagem de teste")

    assert isinstance(exc_info.value, error_class)
    assert isinstance(exc_info.value, DomainError)
    assert isinstance(exc_info.value, Exception)


@pytest.mark.parametrize("error_class", ALL_SUBCLASSES)
def test_subclass_preserves_message_passed_to_exception_init(
    error_class: type[DomainError],
) -> None:
    error = error_class("mensagem especifica")

    assert str(error) == "mensagem especifica"


@pytest.mark.parametrize("error_class", ALL_SUBCLASSES)
def test_subclass_is_catchable_by_its_own_specific_type(
    error_class: type[DomainError],
) -> None:
    with pytest.raises(error_class):
        raise error_class("erro especifico")


# --- Cada subclasse individualmente (nome explicito, sem parametrize) ---


def test_download_error_is_caught_as_download_error() -> None:
    with pytest.raises(DownloadError):
        raise DownloadError("falha no download da faixa")


def test_download_error_is_also_caught_as_domain_error() -> None:
    with pytest.raises(DomainError):
        raise DownloadError("falha no download da faixa")


def test_search_resolution_error_is_caught_as_search_resolution_error() -> None:
    with pytest.raises(SearchResolutionError):
        raise SearchResolutionError("nenhum candidato encontrado")


def test_search_resolution_error_is_also_caught_as_domain_error() -> None:
    with pytest.raises(DomainError):
        raise SearchResolutionError("nenhum candidato encontrado")


def test_playlist_parse_error_is_caught_as_playlist_parse_error() -> None:
    with pytest.raises(PlaylistParseError):
        raise PlaylistParseError("YAML invalido")


def test_playlist_parse_error_is_also_caught_as_domain_error() -> None:
    with pytest.raises(DomainError):
        raise PlaylistParseError("YAML invalido")


def test_invalid_options_error_is_caught_as_invalid_options_error() -> None:
    with pytest.raises(InvalidOptionsError):
        raise InvalidOptionsError("opcoes invalidas")


def test_invalid_options_error_is_also_caught_as_domain_error() -> None:
    with pytest.raises(DomainError):
        raise InvalidOptionsError("opcoes invalidas")


# --- API publica do pacote errors/__init__.py ---


def test_errors_package_exports_all_five_error_classes() -> None:
    from play_downloader.domain import errors

    assert errors.DomainError is DomainError
    assert errors.DownloadError is DownloadError
    assert errors.SearchResolutionError is SearchResolutionError
    assert errors.PlaylistParseError is PlaylistParseError
    assert errors.InvalidOptionsError is InvalidOptionsError
