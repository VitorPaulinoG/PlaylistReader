"""Port `PlaylistParser` - contrato para leitura de um arquivo de playlist.

Réplica, com a assinatura adaptada às Entities desta reescrita, do Port
legado `playlist_downloader/services/playlist_parser.py`. A implementação
concreta (`YamlPlaylistParser`, em `infrastructure/parsers/`) é responsável
por converter o arquivo de origem em uma `Playlist` completa.

Paginação **não** é responsabilidade deste Port (DA-08 em `agents/plan.md`):
`parse` sempre retorna a `Playlist` inteira, e é `AutomatedDownloadUseCase`
quem seleciona a página de faixas a processar.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from play_downloader.domain.entities.playlist import Playlist


class PlaylistParser(Protocol):
    """Lê um arquivo de playlist e o converte em uma `Playlist` de domínio.

    Implementações concretas levantam `PlaylistParseError` (de
    `domain/errors/`) quando o arquivo não existe, é sintaticamente
    inválido ou tem estrutura raiz inesperada. Uma playlist estruturalmente
    válida mas sem faixas não é um erro — `parse` retorna uma `Playlist`
    com `tracks=[]` (estado "Empty", tratado pela UI, ver DA-06).
    """

    def parse(self, path: Path) -> Playlist: ...
