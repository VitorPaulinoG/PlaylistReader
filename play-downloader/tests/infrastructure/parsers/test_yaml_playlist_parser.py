"""Testes do adapter `YamlPlaylistParser`.

Usa fixtures de YAML reais em `tests/fixtures/playlists/` (válido, vazio,
inválido) e arquivos gerados via `tmp_path` do pytest para os demais
cenários - nunca mocka `yaml.safe_load` (ver task-011, acceptance criteria).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from play_downloader.domain.entities.playlist import Playlist
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError
from play_downloader.infrastructure.parsers.yaml_playlist_parser import (
    YamlPlaylistParser,
)

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "playlists"


class TestParseValidPlaylist:
    def test_should_return_playlist_with_name_tracks_and_source_path(self) -> None:
        path = FIXTURES_DIR / "valid_playlist.yaml"

        playlist = YamlPlaylistParser().parse(path)

        assert isinstance(playlist, Playlist)
        assert playlist.name == "Minha Playlist de Teste"
        assert playlist.source_path == path
        assert len(playlist.tracks) == 3

    def test_should_map_all_track_fields_when_present(self) -> None:
        path = FIXTURES_DIR / "valid_playlist.yaml"

        playlist = YamlPlaylistParser().parse(path)

        first_track = playlist.tracks[0]
        assert first_track.title == "Faixa Um"
        assert first_track.artists == ["Artista A"]
        assert first_track.album == "Album Um"
        assert first_track.position == 1
        assert first_track.source_url == "https://example.com/faixa-um"

    def test_should_use_sensible_defaults_for_missing_optional_fields(self) -> None:
        path = FIXTURES_DIR / "valid_playlist.yaml"

        playlist = YamlPlaylistParser().parse(path)

        third_track = playlist.tracks[2]
        assert third_track.title == "Faixa Tres"
        assert third_track.artists == ["Artista D"]
        assert third_track.album is None
        assert third_track.position is None
        assert third_track.source_url is None

    def test_should_support_multiple_artists_per_track(self) -> None:
        path = FIXTURES_DIR / "valid_playlist.yaml"

        playlist = YamlPlaylistParser().parse(path)

        second_track = playlist.tracks[1]
        assert second_track.artists == ["Artista B", "Artista C"]


class TestParseEmptyPlaylist:
    def test_should_return_playlist_with_no_tracks_when_tracks_is_empty_list(
        self,
    ) -> None:
        path = FIXTURES_DIR / "empty_playlist.yaml"

        playlist = YamlPlaylistParser().parse(path)

        assert playlist.name == "Playlist Vazia"
        assert playlist.tracks == []

    def test_should_return_playlist_with_no_tracks_when_tracks_key_is_absent(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "no_tracks_key.yaml"
        yaml_path.write_text(
            'playlist:\n  nome: "Sem chave musicas"\n', encoding="utf-8"
        )

        playlist = YamlPlaylistParser().parse(yaml_path)

        assert playlist.tracks == []

    def test_should_default_name_to_playlist_when_name_is_absent(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "no_name_key.yaml"
        yaml_path.write_text("playlist:\n  musicas: []\n", encoding="utf-8")

        playlist = YamlPlaylistParser().parse(yaml_path)

        assert playlist.name == "Playlist"


class TestParseInvalidYaml:
    def test_should_raise_playlist_parse_error_for_syntactically_invalid_yaml(
        self,
    ) -> None:
        path = FIXTURES_DIR / "invalid_playlist.yaml"

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(path)

    def test_should_never_let_yaml_error_propagate_raw(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "broken.yaml"
        yaml_path.write_text("playlist: [unbalanced\n", encoding="utf-8")

        with pytest.raises(PlaylistParseError) as exc_info:
            YamlPlaylistParser().parse(yaml_path)

        assert "YAML inválido" in str(exc_info.value)


class TestParseMissingRootStructure:
    def test_should_raise_playlist_parse_error_when_playlist_key_is_absent(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "no_root.yaml"
        yaml_path.write_text("not_playlist:\n  name: 'oops'\n", encoding="utf-8")

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(yaml_path)

    def test_should_raise_playlist_parse_error_when_file_is_empty(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "empty_file.yaml"
        yaml_path.write_text("", encoding="utf-8")

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(yaml_path)

    def test_should_raise_playlist_parse_error_when_playlist_value_is_not_a_mapping(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "wrong_type.yaml"
        yaml_path.write_text("playlist: 'just a string'\n", encoding="utf-8")

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(yaml_path)

    def test_should_raise_playlist_parse_error_when_tracks_is_not_a_list(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "tracks_not_list.yaml"
        yaml_path.write_text(
            'playlist:\n  nome: "X"\n  musicas: "not-a-list"\n', encoding="utf-8"
        )

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(yaml_path)


class TestParseInvalidTrackItems:
    def test_should_raise_playlist_parse_error_with_index_when_title_missing(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "missing_title.yaml"
        yaml_path.write_text(
            'playlist:\n'
            '  nome: "X"\n'
            '  musicas:\n'
            '    - artistas: ["Alguem"]\n',
            encoding="utf-8",
        )

        with pytest.raises(PlaylistParseError) as exc_info:
            YamlPlaylistParser().parse(yaml_path)

        assert "item 0" in str(exc_info.value)

    def test_should_raise_playlist_parse_error_with_index_when_artists_missing(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "missing_artists.yaml"
        yaml_path.write_text(
            'playlist:\n'
            '  nome: "X"\n'
            '  musicas:\n'
            '    - nome: "Faixa Solo"\n',
            encoding="utf-8",
        )

        with pytest.raises(PlaylistParseError) as exc_info:
            YamlPlaylistParser().parse(yaml_path)

        assert "item 0" in str(exc_info.value)

    def test_should_point_to_the_correct_index_when_second_item_is_invalid(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "second_item_invalid.yaml"
        yaml_path.write_text(
            'playlist:\n'
            '  nome: "X"\n'
            '  musicas:\n'
            '    - nome: "Faixa Valida"\n'
            '      artistas: ["Alguem"]\n'
            '    - nome: "Faixa Sem Artista"\n',
            encoding="utf-8",
        )

        with pytest.raises(PlaylistParseError) as exc_info:
            YamlPlaylistParser().parse(yaml_path)

        assert "item 1" in str(exc_info.value)

    def test_should_raise_playlist_parse_error_when_track_item_is_not_a_mapping(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "item_not_mapping.yaml"
        yaml_path.write_text(
            'playlist:\n'
            '  nome: "X"\n'
            '  musicas:\n'
            '    - "just a string"\n',
            encoding="utf-8",
        )

        with pytest.raises(PlaylistParseError) as exc_info:
            YamlPlaylistParser().parse(yaml_path)

        assert "item 0" in str(exc_info.value)

    def test_should_raise_playlist_parse_error_when_title_is_empty_string(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "empty_title.yaml"
        yaml_path.write_text(
            'playlist:\n'
            '  nome: "X"\n'
            '  musicas:\n'
            '    - nome: ""\n'
            '      artistas: ["Alguem"]\n',
            encoding="utf-8",
        )

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(yaml_path)

    def test_should_raise_playlist_parse_error_when_artists_is_empty_list(
        self, tmp_path: Path
    ) -> None:
        yaml_path = tmp_path / "empty_artists.yaml"
        yaml_path.write_text(
            'playlist:\n'
            '  nome: "X"\n'
            '  musicas:\n'
            '    - nome: "Faixa"\n'
            '      artistas: []\n',
            encoding="utf-8",
        )

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(yaml_path)


class TestParseMissingFile:
    def test_should_raise_playlist_parse_error_when_file_does_not_exist(
        self, tmp_path: Path
    ) -> None:
        missing_path = tmp_path / "does_not_exist.yaml"

        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(missing_path)

    def test_should_raise_playlist_parse_error_when_path_is_a_directory(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(PlaylistParseError):
            YamlPlaylistParser().parse(tmp_path)
