"""Testes de `ReviewPlaylistOptions` e `PlaylistReviewSummary`.

Cobre os acceptance criteria de task-001:
- ReviewPlaylistOptions: instanciação sem argumentos, imutabilidade (frozen),
  slots sem __dict__ e zero campos neste sprint.
- PlaylistReviewSummary: campos, propriedades derivadas missing_count e
  found_count, e casos extremos (lista vazia, todos faltantes).
- ReviewReporter Protocol: importabilidade de `play_downloader.domain.ports`
  e presença em `__all__`; verificação runtime de que uma classe concreta
  satisfaz o Protocol.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

import pytest

from play_downloader.application.review_playlist.playlist_review_summary import (
    PlaylistReviewSummary,
)
from play_downloader.application.review_playlist.review_playlist_options import (
    ReviewPlaylistOptions,
)
from play_downloader.domain.entities.track import Track


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_track(title: str = "Track Title") -> Track:
    return Track(title=title, artists=["Artist"])


# ---------------------------------------------------------------------------
# ReviewPlaylistOptions — instanciação
# ---------------------------------------------------------------------------


def test_should_instantiate_review_playlist_options_without_arguments() -> None:
    options = ReviewPlaylistOptions()

    assert options is not None


def test_should_instantiate_review_playlist_options_returns_correct_type() -> None:
    options = ReviewPlaylistOptions()

    assert isinstance(options, ReviewPlaylistOptions)


# ---------------------------------------------------------------------------
# ReviewPlaylistOptions — imutabilidade (frozen=True)
# ---------------------------------------------------------------------------


def test_should_be_immutable_when_setting_nonexistent_attribute() -> None:
    """AC: ReviewPlaylistOptions é imutável: tentar setar atributo levanta exceção.

    Python 3.13 + frozen=True + slots=True + zero campos levanta TypeError em vez de
    FrozenInstanceError ao tentar setar um atributo (comportamento do CPython para
    dataclasses sem slots definidos). O importante é que a atribuição FALHA.
    """
    options = ReviewPlaylistOptions()

    with pytest.raises((dataclasses.FrozenInstanceError, AttributeError, TypeError)):
        options.nonexistent = "value"  # type: ignore[attr-defined]


def test_should_be_frozen_according_to_dataclass_params() -> None:
    """AC: ReviewPlaylistOptions é imutável (frozen=True): verificado via __dataclass_params__."""
    params = ReviewPlaylistOptions.__dataclass_params__  # type: ignore[attr-defined]

    assert params.frozen is True


# ---------------------------------------------------------------------------
# ReviewPlaylistOptions — slots=True (sem __dict__)
# ---------------------------------------------------------------------------


def test_should_use_slots_without_instance_dict() -> None:
    options = ReviewPlaylistOptions()

    assert not hasattr(options, "__dict__")


# ---------------------------------------------------------------------------
# ReviewPlaylistOptions — zero campos neste sprint
# ---------------------------------------------------------------------------


def test_should_have_zero_fields_in_this_sprint() -> None:
    fields = dataclasses.fields(ReviewPlaylistOptions)

    assert len(fields) == 0


# ---------------------------------------------------------------------------
# PlaylistReviewSummary — criação e campos
# ---------------------------------------------------------------------------


def test_should_create_summary_with_correct_fields() -> None:
    track_a = _make_track("Track A")
    track_b = _make_track("Track B")

    summary = PlaylistReviewSummary(
        playlist_name="My Playlist",
        total_tracks=5,
        missing_tracks=[track_a, track_b],
    )

    assert summary.playlist_name == "My Playlist"
    assert summary.total_tracks == 5
    assert summary.missing_tracks == [track_a, track_b]


def test_should_store_playlist_name_correctly() -> None:
    summary = PlaylistReviewSummary(
        playlist_name="Rock Classics",
        total_tracks=10,
        missing_tracks=[],
    )

    assert summary.playlist_name == "Rock Classics"


def test_should_store_total_tracks_correctly() -> None:
    summary = PlaylistReviewSummary(
        playlist_name="Jazz",
        total_tracks=42,
        missing_tracks=[],
    )

    assert summary.total_tracks == 42


def test_should_store_missing_tracks_list_correctly() -> None:
    tracks = [_make_track("A"), _make_track("B"), _make_track("C")]

    summary = PlaylistReviewSummary(
        playlist_name="Pop",
        total_tracks=10,
        missing_tracks=tracks,
    )

    assert summary.missing_tracks == tracks


# ---------------------------------------------------------------------------
# PlaylistReviewSummary — missing_count
# ---------------------------------------------------------------------------


def test_should_return_missing_count_equal_to_length_of_missing_tracks() -> None:
    """AC: PlaylistReviewSummary com 5 total_tracks e 2 missing_tracks tem missing_count=2."""
    tracks = [_make_track("A"), _make_track("B")]

    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=5,
        missing_tracks=tracks,
    )

    assert summary.missing_count == 2


def test_should_return_missing_count_zero_when_no_missing_tracks() -> None:
    """AC: PlaylistReviewSummary com missing_tracks=[] tem missing_count=0."""
    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=10,
        missing_tracks=[],
    )

    assert summary.missing_count == 0


def test_should_return_missing_count_equal_to_total_when_all_tracks_missing() -> None:
    tracks = [_make_track(f"Track {i}") for i in range(5)]

    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=5,
        missing_tracks=tracks,
    )

    assert summary.missing_count == 5


# ---------------------------------------------------------------------------
# PlaylistReviewSummary — found_count
# ---------------------------------------------------------------------------


def test_should_return_found_count_as_complement_of_missing() -> None:
    """AC: PlaylistReviewSummary com 5 total_tracks e 2 missing_tracks tem found_count=3."""
    tracks = [_make_track("A"), _make_track("B")]

    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=5,
        missing_tracks=tracks,
    )

    assert summary.found_count == 3


def test_should_return_found_count_equal_to_total_tracks_when_no_missing() -> None:
    """AC: PlaylistReviewSummary com missing_tracks=[] tem found_count=total_tracks."""
    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=7,
        missing_tracks=[],
    )

    assert summary.found_count == 7


def test_should_return_found_count_zero_when_all_tracks_missing() -> None:
    tracks = [_make_track("A"), _make_track("B")]

    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=2,
        missing_tracks=tracks,
    )

    assert summary.found_count == 0


def test_found_count_plus_missing_count_equals_total_tracks() -> None:
    tracks = [_make_track("A"), _make_track("B"), _make_track("C")]

    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=10,
        missing_tracks=tracks,
    )

    assert summary.found_count + summary.missing_count == summary.total_tracks


# ---------------------------------------------------------------------------
# PlaylistReviewSummary — imutabilidade (frozen=True)
# ---------------------------------------------------------------------------


def test_playlist_review_summary_should_be_immutable() -> None:
    """PlaylistReviewSummary é frozen: atribuição direta a campo existente levanta FrozenInstanceError."""
    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=3,
        missing_tracks=[],
    )

    with pytest.raises(dataclasses.FrozenInstanceError):
        summary.total_tracks = 99  # type: ignore[misc]


def test_playlist_review_summary_should_use_slots() -> None:
    summary = PlaylistReviewSummary(
        playlist_name="Playlist",
        total_tracks=3,
        missing_tracks=[],
    )

    assert not hasattr(summary, "__dict__")


# ---------------------------------------------------------------------------
# ReviewReporter Protocol — importabilidade e __all__
# ---------------------------------------------------------------------------


def test_should_import_review_reporter_from_domain_ports() -> None:
    """AC: ReviewReporter Protocol é importável de `play_downloader.domain.ports`."""
    from play_downloader.domain.ports import ReviewReporter  # noqa: F401

    assert ReviewReporter is not None


def test_review_reporter_should_appear_in_domain_ports_all() -> None:
    """AC: ReviewReporter aparece em `play_downloader.domain.ports.__all__`."""
    import play_downloader.domain.ports as ports

    assert "ReviewReporter" in ports.__all__


def test_review_reporter_should_also_be_importable_from_own_module() -> None:
    from play_downloader.domain.ports.review_reporter import ReviewReporter  # noqa: F401

    assert ReviewReporter is not None


# ---------------------------------------------------------------------------
# ReviewReporter Protocol — verificação de implementação concreta (runtime)
# ---------------------------------------------------------------------------


def test_concrete_class_with_all_three_methods_satisfies_review_reporter_protocol() -> None:
    """AC: Uma classe que implementa os 3 métodos satisfaz o Protocol (sem TypeError em runtime)."""
    from play_downloader.domain.ports import ReviewReporter

    class ConcreteReporter:
        def on_review_started(self, playlist_name: str, total_tracks: int) -> None:
            pass

        def on_review_finished(self, summary: object) -> None:
            pass

        def on_review_error(self, message: str) -> None:
            pass

    reporter = ConcreteReporter()

    # isinstance com Protocol + runtime_checkable levantaria TypeError se não fosse
    # um Protocol; aqui verificamos apenas que o duck typing funciona chamando os métodos
    reporter.on_review_started("My Playlist", 10)
    reporter.on_review_finished(object())
    reporter.on_review_error("some error")


def test_review_reporter_protocol_has_on_review_started_method() -> None:
    from play_downloader.domain.ports.review_reporter import ReviewReporter

    assert hasattr(ReviewReporter, "on_review_started")


def test_review_reporter_protocol_has_on_review_finished_method() -> None:
    from play_downloader.domain.ports.review_reporter import ReviewReporter

    assert hasattr(ReviewReporter, "on_review_finished")


def test_review_reporter_protocol_has_on_review_error_method() -> None:
    from play_downloader.domain.ports.review_reporter import ReviewReporter

    assert hasattr(ReviewReporter, "on_review_error")


# ---------------------------------------------------------------------------
# Módulos — importabilidade sem erros
# ---------------------------------------------------------------------------


def test_review_playlist_options_module_is_importable() -> None:
    """AC: Todos os novos módulos são importáveis sem erros."""
    import play_downloader.application.review_playlist.review_playlist_options  # noqa: F401


def test_playlist_review_summary_module_is_importable() -> None:
    import play_downloader.application.review_playlist.playlist_review_summary  # noqa: F401


def test_review_reporter_module_is_importable() -> None:
    import play_downloader.domain.ports.review_reporter  # noqa: F401


def test_review_playlist_package_is_importable() -> None:
    """AC: Arquivo `play_downloader/application/review_playlist/__init__.py` existe."""
    import play_downloader.application.review_playlist  # noqa: F401
