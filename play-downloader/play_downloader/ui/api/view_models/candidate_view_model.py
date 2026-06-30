"""ViewModel que traduz `Candidate` para `dict` JSON-serializável.

Réplica, em formato `dict` puro, do comportamento de `CandidateViewModel`
(`playlist_downloader_ui/view_models/candidate_view_model.py`, Qt) - mesma
lógica de formatação de duração (`m:ss`), adaptada à `Candidate` desta
reescrita (que já carrega `score`/`reasons` como campos próprios, DA-05 em
`agents/plan.md`, sem o wrapper `ScoredCandidate` do legado).
"""

from __future__ import annotations

from dataclasses import dataclass

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track

_UNKNOWN_DURATION = "Desconhecida"


def _format_duration(duration: int | None) -> str:
    """Formata uma duração em segundos para o padrão `m:ss`.

    Retorna `_UNKNOWN_DURATION` quando a duração não está disponível,
    replicando `_formatar_duracao` do `CandidateViewModel` legado.
    """
    if duration is None:
        return _UNKNOWN_DURATION

    minutes, seconds = divmod(duration, 60)
    return f"{minutes}:{seconds:02d}"


@dataclass(frozen=True, slots=True)
class CandidateViewModel:
    """Constrói payloads JSON-serializáveis a partir de `Track`/`Candidate`."""

    @staticmethod
    def from_candidate(
        track: Track,
        candidate_index: int,
        total_candidates: int,
        candidate: Candidate,
    ) -> dict:
        """Payload do callback bloqueante `review_candidate` (painel F).

        `duration_formatted` é a duração de `candidate` formatada como
        `m:ss` (ou `_UNKNOWN_DURATION` quando ausente); `score`/`reasons`
        são serializados como `float`/`list[str]` puros.
        """
        return {
            "track_title": track.display_title,
            "track_artists": list(track.artists),
            "candidate_index": candidate_index,
            "total_candidates": total_candidates,
            "title": candidate.title,
            "url": candidate.url,
            "channel": candidate.channel,
            "duration_formatted": _format_duration(candidate.duration),
            "score": candidate.score,
            "reasons": list(candidate.reasons),
        }
