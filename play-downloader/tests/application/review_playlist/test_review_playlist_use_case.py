"""Testes unitários de `ReviewPlaylistUseCase`.

Usa fakes leves (`FakePlaylistParser`, `FakeReviewReporter`) para isolar
o use case de suas dependências externas (parser real, reporter real) —
mesmo padrão de `tests/application/automated_download/test_automated_download_use_case.py`.

Cenários cobertos:
  - Happy path: faixa com match exato → não aparece em missing_tracks.
  - Happy path: faixa sem match → aparece em missing_tracks.
  - Playlist vazia → PlaylistReviewSummary com missing_tracks=[].
  - Todas as faixas encontradas → missing_count == 0.
  - Nenhuma faixa encontrada → missing_count == total_tracks.
  - Matching com prefixo de posição: '01 - bohemian rhapsody.mp3' encontra
    track.title='Bohemian Rhapsody'.
  - Matching com acentos: track.title='Café' encontra 'cafe.mp3'.
  - YAML inválido (PlaylistParseError) → on_review_started NÃO chamado.
  - output_dir inexistente → DomainError ANTES de on_review_started.
  - output_dir é arquivo, não diretório → DomainError.
  - PermissionError em iterdir → DomainError encapsulado.
  - on_review_started chamado com playlist_name e total_tracks corretos.
  - on_review_finished chamado com PlaylistReviewSummary correta.
  - _normalize testada diretamente como função de módulo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from play_downloader.application.review_playlist.playlist_review_summary import (
    PlaylistReviewSummary,
)
from play_downloader.application.review_playlist.review_playlist_options import (
    ReviewPlaylistOptions,
)
from play_downloader.application.review_playlist.review_playlist_use_case import (
    ReviewPlaylistUseCase,
    _normalize,
)
from play_downloader.domain.entities.playlist import Playlist
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError


# --- Fakes de Ports ---


@dataclass(slots=True)
class FakePlaylistParser:
    """Parser fake: retorna uma `Playlist` pré-configurada ou levanta erro."""

    playlist: Playlist
    raise_error: PlaylistParseError | None = None

    def parse(self, path: Path) -> Playlist:
        if self.raise_error is not None:
            raise self.raise_error
        return self.playlist


@dataclass(slots=True)
class FakeReviewReporter:
    """Reporter fake: registra todas as chamadas para asserção posterior."""

    started_calls: list[tuple[str, int]] = field(default_factory=list)
    finished_calls: list[PlaylistReviewSummary] = field(default_factory=list)
    error_calls: list[str] = field(default_factory=list)

    def on_review_started(self, playlist_name: str, total_tracks: int) -> None:
        self.started_calls.append((playlist_name, total_tracks))

    def on_review_finished(self, summary: PlaylistReviewSummary) -> None:
        self.finished_calls.append(summary)

    def on_review_error(self, message: str) -> None:
        self.error_calls.append(message)


# --- Helpers ---


def _track(title: str = "Track A", artists: list[str] | None = None) -> Track:
    return Track(title=title, artists=artists or ["Artist A"])


def _playlist(
    tracks: list[Track],
    name: str = "My Playlist",
    source_path: Path = Path("playlist.yaml"),
) -> Playlist:
    return Playlist(name=name, tracks=tracks, source_path=source_path)


def _make_use_case(
    tracks: list[Track] | None = None,
    playlist_name: str = "My Playlist",
    parser_error: PlaylistParseError | None = None,
    reporter: FakeReviewReporter | None = None,
) -> tuple[ReviewPlaylistUseCase, FakePlaylistParser, FakeReviewReporter]:
    if tracks is None:
        tracks = [_track()]
    playlist = _playlist(tracks, name=playlist_name)
    parser = FakePlaylistParser(playlist=playlist, raise_error=parser_error)
    reporter = reporter or FakeReviewReporter()
    use_case = ReviewPlaylistUseCase(parser=parser, reporter=reporter)
    return use_case, parser, reporter


# --- Testes de _normalize (função de módulo) ---


def test_normalize_lowercases_input() -> None:
    assert _normalize("BOHEMIAN RHAPSODY") == "bohemian rhapsody"


def test_normalize_removes_accents() -> None:
    assert _normalize("Café") == "cafe"


def test_normalize_removes_special_characters() -> None:
    assert _normalize("hello-world!") == "hello world"


def test_normalize_collapses_multiple_spaces() -> None:
    assert _normalize("  foo   bar  ") == "foo bar"


def test_normalize_handles_complex_accented_phrase() -> None:
    assert _normalize("Café da manhã") == "cafe da manha"


def test_normalize_returns_empty_string_for_all_special_chars() -> None:
    assert _normalize("!!!") == ""


def test_normalize_handles_position_prefix_pattern() -> None:
    # "01 - Bohemian Rhapsody" → "01 bohemian rhapsody"
    result = _normalize("01 - Bohemian Rhapsody")
    assert result == "01 bohemian rhapsody"


# --- Testes de _scan_audio_stems ---


def test_scan_audio_stems_returns_normalized_stems_for_audio_files(tmp_path: Path) -> None:
    (tmp_path / "bohemian rhapsody.mp3").touch()
    (tmp_path / "stairway to heaven.flac").touch()

    stems = ReviewPlaylistUseCase._scan_audio_stems(tmp_path)

    assert "bohemian rhapsody" in stems
    assert "stairway to heaven" in stems


def test_scan_audio_stems_ignores_non_audio_extensions(tmp_path: Path) -> None:
    (tmp_path / "song.txt").touch()
    (tmp_path / "song.jpg").touch()
    (tmp_path / "song.pdf").touch()

    stems = ReviewPlaylistUseCase._scan_audio_stems(tmp_path)

    assert stems == frozenset()


def test_scan_audio_stems_recognizes_all_supported_extensions(tmp_path: Path) -> None:
    extensions = [".mp3", ".flac", ".m4a", ".ogg", ".wav", ".opus", ".aac"]
    for ext in extensions:
        (tmp_path / f"song{ext}").touch()

    stems = ReviewPlaylistUseCase._scan_audio_stems(tmp_path)

    assert stems == frozenset({"song"})


def test_scan_audio_stems_returns_empty_frozenset_for_empty_directory(
    tmp_path: Path,
) -> None:
    stems = ReviewPlaylistUseCase._scan_audio_stems(tmp_path)
    assert stems == frozenset()


def test_scan_audio_stems_normalizes_stems_with_accents(tmp_path: Path) -> None:
    (tmp_path / "Café.mp3").touch()

    stems = ReviewPlaylistUseCase._scan_audio_stems(tmp_path)

    assert "cafe" in stems


@pytest.mark.skipif(os.getuid() == 0, reason="root ignora chmod")
def test_scan_audio_stems_raises_domain_error_on_permission_error(
    tmp_path: Path,
) -> None:
    os.chmod(tmp_path, 0o000)
    try:
        with pytest.raises(DomainError, match="permissão"):
            ReviewPlaylistUseCase._scan_audio_stems(tmp_path)
    finally:
        os.chmod(tmp_path, 0o755)


# --- Testes de _has_match ---


def test_has_match_returns_true_for_exact_title_match() -> None:
    track = _track("Bohemian Rhapsody")
    stems = frozenset({"bohemian rhapsody"})
    assert ReviewPlaylistUseCase._has_match(track, stems) is True


def test_has_match_returns_false_when_no_match() -> None:
    track = _track("Bohemian Rhapsody")
    stems = frozenset({"stairway to heaven"})
    assert ReviewPlaylistUseCase._has_match(track, stems) is False


def test_has_match_returns_true_for_prefix_position_pattern() -> None:
    # Stem "01 bohemian rhapsody" contém "bohemian rhapsody".
    track = _track("Bohemian Rhapsody")
    stems = frozenset({"01 bohemian rhapsody"})
    assert ReviewPlaylistUseCase._has_match(track, stems) is True


def test_has_match_returns_true_for_accented_title_matching_normalized_stem() -> None:
    track = _track("Café")
    stems = frozenset({"cafe"})
    assert ReviewPlaylistUseCase._has_match(track, stems) is True


def test_has_match_returns_false_for_empty_normalized_title() -> None:
    # Título com apenas caracteres especiais → normaliza para "" → sem match.
    track = _track("!!!---")
    stems = frozenset({"some song"})
    assert ReviewPlaylistUseCase._has_match(track, stems) is False


def test_has_match_is_case_insensitive() -> None:
    track = _track("BOHEMIAN RHAPSODY")
    stems = frozenset({"bohemian rhapsody"})
    assert ReviewPlaylistUseCase._has_match(track, stems) is True


# --- Testes de execute() — happy paths ---


def test_execute_returns_playlist_review_summary(tmp_path: Path) -> None:
    use_case, _, _ = _make_use_case(tracks=[_track("Song A")])
    (tmp_path / "song a.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert isinstance(summary, PlaylistReviewSummary)


def test_execute_track_with_exact_match_is_not_in_missing_tracks(tmp_path: Path) -> None:
    use_case, _, _ = _make_use_case(tracks=[_track("Bohemian Rhapsody")])
    (tmp_path / "bohemian rhapsody.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []
    assert summary.missing_count == 0
    assert summary.found_count == 1


def test_execute_track_without_match_appears_in_missing_tracks(tmp_path: Path) -> None:
    track = _track("Bohemian Rhapsody")
    use_case, _, _ = _make_use_case(tracks=[track])
    (tmp_path / "stairway to heaven.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == [track]
    assert summary.missing_count == 1
    assert summary.found_count == 0


def test_execute_empty_playlist_returns_summary_with_no_missing_tracks(
    tmp_path: Path,
) -> None:
    use_case, _, _ = _make_use_case(tracks=[])

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []
    assert summary.total_tracks == 0
    assert summary.missing_count == 0
    assert summary.found_count == 0


def test_execute_all_tracks_found_returns_missing_count_zero(tmp_path: Path) -> None:
    tracks = [_track("Song A"), _track("Song B")]
    use_case, _, _ = _make_use_case(tracks=tracks)
    (tmp_path / "song a.mp3").touch()
    (tmp_path / "song b.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_count == 0
    assert summary.found_count == 2


def test_execute_no_tracks_found_returns_missing_count_equals_total(tmp_path: Path) -> None:
    tracks = [_track("Song A"), _track("Song B")]
    use_case, _, _ = _make_use_case(tracks=tracks)
    # Diretório vazio — nenhum arquivo de áudio.

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_count == 2
    assert summary.found_count == 0


def test_execute_position_prefix_file_matches_track(tmp_path: Path) -> None:
    track = _track("Bohemian Rhapsody")
    use_case, _, _ = _make_use_case(tracks=[track])
    (tmp_path / "01 - bohemian rhapsody.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []


def test_execute_accented_title_matches_normalized_filename(tmp_path: Path) -> None:
    track = _track("Café da manhã")
    use_case, _, _ = _make_use_case(tracks=[track])
    (tmp_path / "cafe da manha.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []


def test_execute_accented_title_cafe_matches_cafe_mp3(tmp_path: Path) -> None:
    track = _track("Café")
    use_case, _, _ = _make_use_case(tracks=[track])
    (tmp_path / "cafe.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []


def test_execute_mixed_found_and_missing_tracks(tmp_path: Path) -> None:
    track_found = _track("Song A")
    track_missing = _track("Song B")
    use_case, _, _ = _make_use_case(tracks=[track_found, track_missing])
    (tmp_path / "song a.mp3").touch()

    summary = use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == [track_missing]
    assert summary.found_count == 1
    assert summary.missing_count == 1


# --- Testes de execute() — notificações ao reporter ---


def test_execute_calls_on_review_started_with_correct_playlist_name_and_total(
    tmp_path: Path,
) -> None:
    tracks = [_track("Song A"), _track("Song B")]
    use_case, _, reporter = _make_use_case(tracks=tracks, playlist_name="Rock Classics")

    use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert len(reporter.started_calls) == 1
    assert reporter.started_calls[0] == ("Rock Classics", 2)


def test_execute_calls_on_review_started_exactly_once(tmp_path: Path) -> None:
    use_case, _, reporter = _make_use_case(tracks=[_track()])

    use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert len(reporter.started_calls) == 1


def test_execute_calls_on_review_finished_exactly_once_on_success(
    tmp_path: Path,
) -> None:
    use_case, _, reporter = _make_use_case(tracks=[_track()])

    use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert len(reporter.finished_calls) == 1


def test_execute_passes_correct_summary_to_on_review_finished(tmp_path: Path) -> None:
    track_missing = _track("Missing Song")
    use_case, _, reporter = _make_use_case(
        tracks=[_track("Found Song"), track_missing], playlist_name="Test Playlist"
    )
    (tmp_path / "found song.mp3").touch()

    use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert len(reporter.finished_calls) == 1
    summary = reporter.finished_calls[0]
    assert summary.playlist_name == "Test Playlist"
    assert summary.total_tracks == 2
    assert summary.missing_tracks == [track_missing]
    assert summary.missing_count == 1
    assert summary.found_count == 1


def test_execute_never_calls_on_review_error(tmp_path: Path) -> None:
    use_case, _, reporter = _make_use_case(tracks=[_track()])

    use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert reporter.error_calls == []


# --- Testes de execute() — cenários de erro ---


def test_execute_propagates_playlist_parse_error_without_calling_on_review_started(
    tmp_path: Path,
) -> None:
    parse_error = PlaylistParseError("YAML inválido")
    use_case, _, reporter = _make_use_case(parser_error=parse_error)

    with pytest.raises(PlaylistParseError, match="YAML inválido"):
        use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())

    assert reporter.started_calls == []
    assert reporter.finished_calls == []


def test_execute_raises_domain_error_when_output_dir_does_not_exist(
    tmp_path: Path,
) -> None:
    use_case, _, reporter = _make_use_case()
    nonexistent = tmp_path / "does_not_exist"

    with pytest.raises(DomainError):
        use_case.execute(tmp_path / "playlist.yaml", nonexistent, ReviewPlaylistOptions())

    assert reporter.started_calls == []


def test_execute_raises_domain_error_before_on_review_started_when_dir_invalid(
    tmp_path: Path,
) -> None:
    """Garante que a validação do diretório ocorre ANTES de on_review_started."""
    use_case, _, reporter = _make_use_case()
    nonexistent = tmp_path / "no_such_dir"

    with pytest.raises(DomainError):
        use_case.execute(tmp_path / "playlist.yaml", nonexistent, ReviewPlaylistOptions())

    # Reporter NÃO deve ter sido notificado.
    assert reporter.started_calls == []
    assert reporter.finished_calls == []


def test_execute_raises_domain_error_when_output_dir_is_a_file(tmp_path: Path) -> None:
    file_path = tmp_path / "i_am_a_file.mp3"
    file_path.touch()
    use_case, _, reporter = _make_use_case()

    with pytest.raises(DomainError):
        use_case.execute(tmp_path / "playlist.yaml", file_path, ReviewPlaylistOptions())

    assert reporter.started_calls == []


@pytest.mark.skipif(os.getuid() == 0, reason="root ignora chmod")
def test_execute_raises_domain_error_on_permission_error_in_scan(
    tmp_path: Path,
) -> None:
    use_case, _, reporter = _make_use_case()
    os.chmod(tmp_path, 0o000)
    try:
        with pytest.raises(DomainError, match="permissão"):
            use_case.execute(tmp_path / "playlist.yaml", tmp_path, ReviewPlaylistOptions())
    finally:
        os.chmod(tmp_path, 0o755)

    # on_review_started NÃO deve ter sido chamado (erro ocorre antes).
    assert reporter.started_calls == []


# --- Testes de PlaylistReviewSummary (propriedades) ---


def test_playlist_review_summary_missing_count_and_found_count() -> None:
    tracks = [_track(f"Track {i}") for i in range(5)]
    missing = tracks[:2]
    summary = PlaylistReviewSummary(
        playlist_name="Test", total_tracks=5, missing_tracks=missing
    )
    assert summary.missing_count == 2
    assert summary.found_count == 3


def test_playlist_review_summary_with_no_missing_tracks() -> None:
    summary = PlaylistReviewSummary(
        playlist_name="Test", total_tracks=3, missing_tracks=[]
    )
    assert summary.missing_count == 0
    assert summary.found_count == 3
