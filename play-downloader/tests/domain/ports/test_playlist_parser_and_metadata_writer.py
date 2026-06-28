"""Testes dos Ports `PlaylistParser` e `MetadataWriter`.

Protocols não têm comportamento próprio a testar (são apenas contratos),
então estes testes cobrem: (1) que os módulos importam sem erro, (2) que a
assinatura exposta é exatamente a especificada em `agents/plan.md` Seção 5,
e (3) que um objeto duck-typed que implementa os métodos é estruturalmente
compatível com o Protocol (verificado via `isinstance` com
`@runtime_checkable`, sem alterar a definição pública do Port em produção).
"""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import Protocol, runtime_checkable

from play_downloader.domain.entities.playlist import Playlist
from play_downloader.domain.entities.track import Track
from play_downloader.domain.ports.metadata_writer import MetadataWriter
from play_downloader.domain.ports.playlist_parser import PlaylistParser


# --- PlaylistParser ---


def test_playlist_parser_is_a_protocol() -> None:
    assert issubclass(PlaylistParser, Protocol)


def test_playlist_parser_has_a_single_parse_method() -> None:
    members = [name for name in vars(PlaylistParser) if not name.startswith("_")]

    assert members == ["parse"]


def test_playlist_parser_parse_signature_matches_contract() -> None:
    signature = inspect.signature(PlaylistParser.parse)
    parameters = list(signature.parameters)

    assert parameters == ["self", "path"]
    assert signature.parameters["path"].annotation == "Path"
    assert signature.return_annotation == "Playlist"


def test_duck_typed_object_implementing_parse_satisfies_the_protocol() -> None:
    @runtime_checkable
    class _RuntimeCheckablePlaylistParser(Protocol):
        def parse(self, path: Path) -> Playlist: ...

    class FakeParser:
        def parse(self, path: Path) -> Playlist:
            return Playlist(name="Fake", tracks=[], source_path=path)

    fake_parser = FakeParser()

    assert isinstance(fake_parser, _RuntimeCheckablePlaylistParser)


# --- MetadataWriter ---


def test_metadata_writer_is_a_protocol() -> None:
    assert issubclass(MetadataWriter, Protocol)


def test_metadata_writer_has_a_single_write_method() -> None:
    members = [name for name in vars(MetadataWriter) if not name.startswith("_")]

    assert members == ["write"]


def test_metadata_writer_write_signature_matches_contract() -> None:
    signature = inspect.signature(MetadataWriter.write)
    parameters = list(signature.parameters)

    assert parameters == ["self", "filepath", "track"]
    assert signature.parameters["filepath"].annotation == "Path"
    assert signature.parameters["track"].annotation == "Track"
    assert signature.return_annotation == "None"


def test_duck_typed_object_implementing_write_satisfies_the_protocol() -> None:
    @runtime_checkable
    class _RuntimeCheckableMetadataWriter(Protocol):
        def write(self, filepath: Path, track: Track) -> None: ...

    class FakeWriter:
        def __init__(self) -> None:
            self.calls: list[tuple[Path, Track]] = []

        def write(self, filepath: Path, track: Track) -> None:
            self.calls.append((filepath, track))

    fake_writer = FakeWriter()

    assert isinstance(fake_writer, _RuntimeCheckableMetadataWriter)


# --- Regra de dependência (domain nunca importa de application/infrastructure/ui) ---


def _import_statements(module: object) -> list[str]:
    return [
        line.strip()
        for line in inspect.getsource(module).splitlines()
        if line.strip().startswith(("import ", "from "))
    ]


def test_playlist_parser_module_does_not_import_outer_layers() -> None:
    import play_downloader.domain.ports.playlist_parser as module

    imports = _import_statements(module)

    assert not any("application" in line for line in imports)
    assert not any("infrastructure" in line for line in imports)
    assert not any("play_downloader.ui" in line for line in imports)


def test_metadata_writer_module_does_not_import_outer_layers() -> None:
    import play_downloader.domain.ports.metadata_writer as module

    imports = _import_statements(module)

    assert not any("application" in line for line in imports)
    assert not any("infrastructure" in line for line in imports)
    assert not any("play_downloader.ui" in line for line in imports)
