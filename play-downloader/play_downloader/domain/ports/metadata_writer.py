"""Port `MetadataWriter` - contrato para escrita de metadados ID3 em um arquivo.

Réplica idêntica, na assinatura, do Port legado
`playlist_downloader/services/metadata_writer.py`. A implementação concreta
(`Id3MetadataWriter`, em `infrastructure/writers/`) grava as tags `TIT2`,
`TPE1`, `TALB` e `TRCK` no arquivo de áudio já baixado, a partir dos campos
da `Track` de domínio.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from play_downloader.domain.entities.track import Track


class MetadataWriter(Protocol):
    """Escreve as tags de metadados de uma `Track` em um arquivo já baixado.

    Implementações concretas convertem qualquer falha da biblioteca externa
    de manipulação de tags em uma subclasse de `DomainError` antes de
    propagar (ver `docs/details/code-patterns.md`) — este Port não declara
    nenhuma exceção própria, pois é a implementação de Infrastructure quem
    decide o tratamento de erro apropriado.
    """

    def write(self, filepath: Path, track: Track) -> None: ...
