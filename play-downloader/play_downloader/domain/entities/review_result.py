"""Entity `ReviewResult` - resultado da comparação de uma `Track` com o diretório baixado.

Ver `docs/specs.md` Seção 2 (Entidade: ReviewResult). Consumida apenas pela
feature Revisar Playlist (Sprint 3, BR-030/BR-031), mas é dominio
compartilhado e por isso criada já nesta sprint, conforme orientação do
arquiteto.
"""

from __future__ import annotations

from dataclasses import dataclass

from play_downloader.domain.entities.track import Track


@dataclass(frozen=True, slots=True)
class ReviewResult:
    """Resultado da comparação de uma `Track` do YAML com o diretório já baixado.

    `found` indica se existe um arquivo correspondente à faixa no diretório
    da playlist já baixada (ver BR-030).
    """

    track: Track
    found: bool
