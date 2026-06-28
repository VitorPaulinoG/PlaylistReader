"""Entity `Candidate` - resultado de busca candidato a corresponder a uma `Track`.

Gerado durante o fluxo de Heuristic Search (Download Automatizado com
`smart_search=True`), nunca persistido. Ver `docs/specs.md` Seção 2
(Entidade: Candidate) e DA-05 em `agents/plan.md` - diferente do legado
(`SearchCandidate` + `ScoredCandidate` separados), esta reescrita já modela
`score`/`reasons` como campos da própria Entity, eliminando o wrapper.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Candidate:
    """Vídeo candidato retornado pelo provedor de busca para uma `Track`.

    `score`/`reasons` têm defaults seguros (`0.0`/lista vazia) para permitir
    criar um `Candidate` ainda não pontuado pela heurística (ex: logo após
    `SearchProvider.search_candidates`, antes de `rank_candidates`).
    """

    title: str
    url: str
    channel: str
    duration: int
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)
