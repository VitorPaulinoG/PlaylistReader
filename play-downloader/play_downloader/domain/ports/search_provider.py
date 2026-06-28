"""Port `SearchProvider` - contrato para busca e ranqueamento de candidatos.

Réplica, com a assinatura adaptada às Entities desta reescrita, do
comportamento de busca de
`playlist_downloader/services/downloaders/ytdlp_track_downloader.py` e da
heurística de `playlist_downloader/services/search_resolution.py` (legado).
A implementação concreta (`YtDlpSearchProvider`, em
`infrastructure/search/`) é responsável pela integração externa (subprocess
`yt-dlp`) e por delegar o ranqueamento à heurística pura
(`infrastructure/search/heuristic_scorer.py`).

Ver DA-05 e a Seção 5 ("Contratos dos Ports do Domínio") em
`agents/plan.md`.
"""

from __future__ import annotations

from typing import Protocol

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track


class SearchProvider(Protocol):
    """Busca candidatos externos para uma `Track` e os ranqueia por score.

    Separar `search_candidates` (acesso externo, sem score) de
    `rank_candidates` (heurística pura, com score) permite testar a
    heurística isoladamente do acesso de rede ao provedor externo (mockar
    `search_candidates` retornando candidatos fixos, testar
    `rank_candidates` puro).

    Implementações concretas levantam `SearchResolutionError` (de
    `domain/errors/`), nunca `DownloadError`, quando a busca externa falhar
    ou não retornar candidatos válidos.
    """

    def search_candidates(self, track: Track, candidate_count: int) -> list[Candidate]:
        """Busca até `candidate_count` candidatos externos para `track`.

        Retorna candidatos **sem** score calculado (`score=0.0`,
        `reasons=[]`) - o ranqueamento é responsabilidade exclusiva de
        `rank_candidates`.
        """
        ...

    def rank_candidates(
        self, track: Track, candidates: list[Candidate]
    ) -> list[Candidate]:
        """Aplica a heurística de score a `candidates` e os ordena.

        Retorna uma nova lista, com `score`/`reasons` preenchidos em cada
        `Candidate`, ordenada de forma decrescente por `score`. Usada tanto
        no caminho "smart search sem revisão" (escolhe o primeiro item
        acima do score mínimo) quanto no caminho "smart + review" (itera a
        lista ordenada chamando `reporter.review_candidate` por item).
        """
        ...
