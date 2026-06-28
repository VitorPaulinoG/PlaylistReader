"""Adapter `Id3MetadataWriter` - implementacao do Port `MetadataWriter`.

Replica `playlist_downloader/services/writers/id3_metadata_writer.py`,
adaptado aos novos campos de `Track` (title/artists/album/position em
ingles, em vez de nome/artistas/album/posicao). Usa `mutagen.id3` real
(nenhum mock) para gravar as 4 tags geridas por esta classe: `TIT2`
(titulo de exibicao, replicando `track.titulo_exibicao` do legado via
`Track.display_title` desta reescrita), `TPE1` (lista de artistas),
`TALB` (album) e `TRCK` (posicao).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mutagen.id3 import ID3, ID3NoHeaderError, TALB, TIT2, TPE1, TRCK

from play_downloader.domain.entities.track import Track


@dataclass(slots=True)
class Id3MetadataWriter:
    """Escreve as tags ID3 (`TIT2`, `TPE1`, `TALB`, `TRCK`) de uma `Track`.

    Implementa o Port `MetadataWriter` (`domain/ports/metadata_writer.py`).
    Sobrescreve apenas os 4 campos geridos por esta classe - quaisquer
    outras tags ja presentes no arquivo (ex: `TCON`, capa de album) sao
    preservadas intactas, pois `_load_tags` carrega o objeto `ID3` existente
    em vez de recria-lo do zero quando ja ha um cabecalho ID3.
    """

    def write(self, filepath: Path, track: Track) -> None:
        tags = self._load_tags(filepath)
        tags["TIT2"] = TIT2(encoding=3, text=track.display_title)
        tags["TPE1"] = TPE1(encoding=3, text=track.artists)
        tags["TALB"] = TALB(encoding=3, text=track.album or "")
        tags["TRCK"] = TRCK(encoding=3, text=str(track.position) if track.position is not None else "")
        tags.save(str(filepath))

    @staticmethod
    def _load_tags(filepath: Path) -> ID3:
        try:
            return ID3(str(filepath))
        except ID3NoHeaderError:
            tags = ID3()
            tags.save(str(filepath))
            return ID3(str(filepath))
