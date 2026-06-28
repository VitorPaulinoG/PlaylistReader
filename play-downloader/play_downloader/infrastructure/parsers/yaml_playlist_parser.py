"""Adapter `YamlPlaylistParser` - implementação concreta do Port `PlaylistParser`.

Lê um arquivo YAML de playlist usando `yaml.safe_load` e o converte em uma
`Playlist` de domínio completa (sem paginação - ver DA-08 em
`agents/plan.md`: a seleção de página é responsabilidade exclusiva de
`AutomatedDownloadUseCase`).

**Formato do arquivo de entrada (compatível com o legado):** usa as mesmas
chaves em português do `playlist-downloader` original — `playlist.nome` e
`playlist.musicas` — para que os arquivos YAML existentes funcionem sem
migração. Internamente o domínio ainda usa nomes em inglês (`Track.title`,
`artists`, `album`, `position`, `source_url`); a tradução ocorre aqui no
adapter, na fronteira entre o arquivo do usuário e o domínio.

Estados tratados (ver DA-06 em `agents/plan.md`):

- **Error** (`PlaylistParseError`): arquivo inexistente/ilegível, YAML
  sintaticamente inválido, estrutura raiz sem a chave `playlist`, ou um item
  de `tracks` sem `title`/`artists`.
- **Empty** (não é erro): YAML estruturalmente válido cuja chave `tracks`
  está ausente ou é uma lista vazia - retorna `Playlist(tracks=[])`. A
  distinção entre os dois estados é resolvida pela UI a partir do tipo de
  exceção (ou ausência dela), não por uma subclasse de erro adicional.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from play_downloader.domain.entities.playlist import Playlist
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError

_DEFAULT_PLAYLIST_NAME = "Playlist"


@dataclass(slots=True)
class YamlPlaylistParser:
    """Implementação de `PlaylistParser` baseada em arquivos YAML.

    Formato esperado do arquivo de entrada::

        playlist:
          nome: "Nome da playlist"
          musicas:
            - nome: "Título da faixa"
              artistas: ["Artista 1", "Artista 2"]
              album: "Álbum"
              posicao: 1
              url: "https://..."
    """

    def parse(self, path: Path) -> Playlist:
        """Lê `path` e retorna a `Playlist` completa nele declarada.

        Levanta `PlaylistParseError` quando o arquivo não existe/não pode
        ser aberto, o YAML é sintaticamente inválido, a estrutura raiz não
        tem a chave `playlist`, ou algum item de `tracks` não tem `title`
        ou `artists`. Uma playlist sem faixas (`tracks` ausente ou `[]`) não
        é um erro - retorna `Playlist(tracks=[])` (estado "Empty").
        """
        raw_text = self._read_file(path)
        data = self._load_yaml(raw_text, path)
        playlist_data = self._extract_playlist_section(data, path)

        name = playlist_data.get("nome") or _DEFAULT_PLAYLIST_NAME
        raw_tracks = playlist_data.get("musicas") or []

        if not isinstance(raw_tracks, list):
            raise PlaylistParseError(
                f"Playlist '{path}': a chave 'playlist.musicas' deve ser uma "
                f"lista, recebeu {type(raw_tracks).__name__!r}."
            )

        tracks = [
            self._build_track(item, index, path)
            for index, item in enumerate(raw_tracks)
        ]

        return Playlist(name=name, tracks=tracks, source_path=path)

    @staticmethod
    def _read_file(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except OSError as error:
            raise PlaylistParseError(
                f"Não foi possível abrir o arquivo de playlist '{path}': {error}"
            ) from error

    @staticmethod
    def _load_yaml(raw_text: str, path: Path) -> Any:
        try:
            return yaml.safe_load(raw_text) or {}
        except yaml.YAMLError as error:
            raise PlaylistParseError(
                f"YAML inválido em '{path}': {error}"
            ) from error

    @staticmethod
    def _extract_playlist_section(data: Any, path: Path) -> dict:
        if not isinstance(data, dict) or "playlist" not in data:
            raise PlaylistParseError(
                f"Playlist '{path}': estrutura raiz inválida - esperada a "
                "chave 'playlist' com as sub-chaves 'nome'/'musicas'."
            )

        playlist_data = data["playlist"]
        if not isinstance(playlist_data, dict):
            raise PlaylistParseError(
                f"Playlist '{path}': a chave 'playlist' deve mapear para um "
                f"objeto, recebeu {type(playlist_data).__name__!r}."
            )
        return playlist_data

    @staticmethod
    def _build_track(item: Any, index: int, path: Path) -> Track:
        if not isinstance(item, dict):
            raise PlaylistParseError(
                f"Playlist '{path}': item {index} de 'tracks' deve ser um "
                f"objeto, recebeu {type(item).__name__!r}."
            )

        title = item.get("nome")
        artists = item.get("artistas")

        if not title:
            raise PlaylistParseError(
                f"Playlist '{path}': item {index} de 'musicas' não tem 'nome'."
            )
        if not artists:
            raise PlaylistParseError(
                f"Playlist '{path}': item {index} de 'musicas' não tem 'artistas'."
            )

        return Track(
            title=title,
            artists=list(artists),
            album=item.get("album"),
            position=item.get("posicao"),
            source_url=item.get("url"),
        )
