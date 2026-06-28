"""Testes de `Id3MetadataWriter` usando mutagen real sobre um MP3 de fixture.

Nenhuma chamada de mutagen é mockada (acceptanceCriteria da task-012) - os
testes copiam a fixture `tests/fixtures/audio/sample.mp3` para `tmp_path` e
verificam as tags gravadas relendo o arquivo com `mutagen.id3.ID3`.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from mutagen.id3 import ID3, TCON

from play_downloader.domain.entities.track import Track
from play_downloader.infrastructure.writers.id3_metadata_writer import Id3MetadataWriter

_FIXTURE_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "audio" / "sample.mp3"


@pytest.fixture
def mp3_file(tmp_path: Path) -> Path:
    target = tmp_path / "track.mp3"
    shutil.copyfile(_FIXTURE_PATH, target)
    return target


def test_write_creates_id3_tags_from_scratch_when_no_header_exists(mp3_file: Path) -> None:
    track = Track(
        title="Yesterday",
        artists=["The Beatles", "George Martin"],
        album="Help!",
        position=7,
    )

    Id3MetadataWriter().write(mp3_file, track)

    tags = ID3(str(mp3_file))
    assert tags["TIT2"].text == ["Yesterday - The Beatles"]
    assert tags["TPE1"].text == ["The Beatles", "George Martin"]
    assert tags["TALB"].text == ["Help!"]
    assert tags["TRCK"].text == ["7"]


def test_write_uses_display_title_with_first_artist_for_tit2(mp3_file: Path) -> None:
    track = Track(title="Imagine", artists=["John Lennon"])

    Id3MetadataWriter().write(mp3_file, track)

    tags = ID3(str(mp3_file))
    assert tags["TIT2"].text == ["Imagine - John Lennon"]


def test_write_falls_back_to_title_only_when_no_artists(mp3_file: Path) -> None:
    track = Track(title="Untitled Track", artists=[])

    Id3MetadataWriter().write(mp3_file, track)

    tags = ID3(str(mp3_file))
    assert tags["TIT2"].text == ["Untitled Track"]
    # mutagen descarta frames de texto vazias durante o save() - uma
    # TPE1(text=[]) nao sobrevive a gravacao, entao a tag simplesmente nao
    # existe quando nao ha nenhum artista.
    assert "TPE1" not in tags


def test_write_uses_empty_string_for_album_when_none(mp3_file: Path) -> None:
    track = Track(title="No Album Track", artists=["Solo Artist"], album=None)

    Id3MetadataWriter().write(mp3_file, track)

    tags = ID3(str(mp3_file))
    # mutagen descarta frames de texto vazias durante o save() - uma
    # TALB(text="") nao sobrevive a gravacao quando album e None.
    assert "TALB" not in tags


def test_write_uses_empty_string_for_track_number_when_position_is_none(mp3_file: Path) -> None:
    track = Track(title="No Position Track", artists=["Solo Artist"], position=None)

    Id3MetadataWriter().write(mp3_file, track)

    tags = ID3(str(mp3_file))
    # mutagen descarta frames de texto vazias durante o save() - uma
    # TRCK(text="") nao sobrevive a gravacao quando position e None.
    assert "TRCK" not in tags


def test_write_overwrites_only_managed_fields_when_tags_already_exist(mp3_file: Path) -> None:
    # primeiro write cria o cabecalho ID3 do zero (fixture nao tem nenhum)
    Id3MetadataWriter().write(mp3_file, Track(title="Old Title", artists=["Old Artist"], album="Old Album", position=1))

    existing_tags = ID3(str(mp3_file))
    existing_tags["TCON"] = TCON(encoding=3, text="Rock")
    existing_tags.save(str(mp3_file))

    track = Track(title="New Title", artists=["New Artist"], album="New Album", position=2)

    Id3MetadataWriter().write(mp3_file, track)

    tags = ID3(str(mp3_file))
    assert tags["TIT2"].text == ["New Title - New Artist"]
    assert tags["TPE1"].text == ["New Artist"]
    assert tags["TALB"].text == ["New Album"]
    assert tags["TRCK"].text == ["2"]
    # outra tag preexistente nao gerida por Id3MetadataWriter permanece
    # intacta - confirma que apenas os 4 campos geridos sao sobrescritos.
    assert tags["TCON"].text == ["Rock"]
