"""Entity `Playlist` - coleção de faixas lida a partir de um YAML de origem.

Ver `docs/specs.md` Seção 2 (Entidade: Playlist).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from play_downloader.domain.entities.track import Track


@dataclass(frozen=True, slots=True)
class Playlist:
    """Playlist declarada em um arquivo YAML de origem.

    `tracks` aceita lista vazia sem erro: o estado "Empty" (YAML
    estruturalmente válido mas sem faixas) é responsabilidade do parser/UI,
    não desta Entity (ver DA-06 em `agents/plan.md`).
    """

    name: str
    tracks: list[Track]
    source_path: Path
