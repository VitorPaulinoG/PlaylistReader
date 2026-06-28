"""Heurística de score para candidatos de busca (Heuristic Search).

Porta quase 1:1 a lógica de `playlist_downloader/services/search_resolution.py`
(legado de `playlist-downloader`) para operar sobre as Entities `Track`/
`Candidate` desta reescrita, conforme DA-05 em `agents/plan.md`.

Diferenças deliberadas em relação ao legado:

- Não há mais um wrapper `ScoredCandidate` separado de `SearchCandidate`:
  `Candidate` (`play_downloader/domain/entities/candidate.py`) já carrega
  `score`/`reasons` como campos próprios (`docs/specs.md` Seção 2). Por isso
  `score_candidate` retorna uma NOVA instância de `Candidate` (via
  `dataclasses.replace`, já que `Candidate` é frozen) em vez de envelopar o
  candidato cru em um objeto de score separado.
- A comparação de duração do legado (delta entre a duração esperada da faixa
  e `candidate.duration`, linhas 75-87 de `search_resolution.py`) é OMITIDA
  nesta reescrita: `Track` (`play_downloader/domain/entities/track.py`,
  task-003) não possui nenhum campo de duração esperada — `docs/specs.md`
  não lista esse campo para `Track` nesta reescrita. Esta omissão é
  deliberada, não um bug: sem uma duração esperada para comparar, não há
  delta a calcular.
- `Candidate` desta reescrita não modela `artist`/`album`/`uploader` como
  campos próprios e separados de `channel` (diferente de `SearchCandidate`
  legado) — apenas `title`, `url`, `channel`, `duration`. O texto combinado
  usado para a heurística de "artista no texto"/"álbum no texto"/"termos
  negativos/oficiais" é montado a partir de `candidate.title` +
  `candidate.channel`, que é onde o provedor de busca (yt-dlp) normalmente
  já embute essas informações (ex: canais oficiais de artista, "Topic").
- `title_match` (campo booleano do `ScoredCandidate` legado, usado por
  `choose_best_candidate` para decidir se o melhor candidato é "bom o
  suficiente") não é exposto na Entity `Candidate` pública — é recalculado
  pela função auxiliar `is_acceptable_match`, que decide a aceitabilidade
  combinando o `title_match` interno com `MINIMUM_SCORE` (replicando a
  lógica de `choose_best_candidate` do legado), sem alterar o contrato
  público de `Candidate` (ver DA-05, "Consequências").

Este módulo é puro: nenhuma chamada de rede, subprocess ou I/O. Pode ser
testado totalmente isolado de `YtDlpSearchProvider` (task-014).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track

#: Decisão fixa nesta sprint (DA-04/DA-05): não há campo em
#: `AutomatedDownloadOptions` para o usuário desligar a preferência por
#: fontes oficiais — `agents/spec.md` Seção 9 não lista nenhum controle de
#: UI para isso no painel D.
PREFER_OFFICIAL = True

#: Score mínimo para um candidato ser considerado "bom o suficiente" quando
#: `smart_search=True` e `review_search=False` (replica `minimum_score=40`
#: de `choose_best_candidate` no legado).
MINIMUM_SCORE = 40

NEGATIVE_TERMS = {
    "analysis",
    "analise",
    "cover",
    "karaoke",
    "instrumental",
    "live",
    "lyrics",
    "reaction",
    "review",
    "remix",
    "slowed",
    "reverb",
    "tribute",
}

OFFICIAL_TERMS = {
    "official",
    "official audio",
    "official video",
    "provided to youtube",
    "topic",
}


def _normalize_text(value: str | None) -> str:
    """Normaliza texto para comparação (replica `text_utils.normalize_text`).

    Remove acentos, converte para minúsculas, troca qualquer caractere que
    não seja letra/dígito/espaço por espaço, e colapsa espaços repetidos.
    """
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    lowered = ascii_text.lower()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", lowered)
    collapsed = re.sub(r"\s+", " ", cleaned).strip()
    return collapsed


def _title_match_flags(track: Track, candidate: Candidate) -> tuple[bool, bool, bool, str]:
    """Calcula os 3 níveis de correspondência de título e o texto combinado.

    Retorna `(exact_title, strong_title, title_match, combined_text)`.
    `combined_text` é reaproveitado pelas demais heurísticas (artista,
    álbum, termos negativos/oficiais) desta função e de `score_candidate`.
    """
    title_query = _normalize_text(track.title)
    candidate_title = _normalize_text(candidate.title)
    channel_text = _normalize_text(candidate.channel)
    combined_text = " ".join(part for part in [candidate_title, channel_text] if part)

    title_tokens = [token for token in title_query.split() if token]
    token_hits = sum(1 for token in title_tokens if token in candidate_title)
    title_ratio = (token_hits / len(title_tokens)) if title_tokens else 0.0
    exact_title = bool(title_query and title_query in candidate_title)
    strong_title = exact_title or title_ratio >= 0.8
    title_match = exact_title or title_ratio >= 0.6

    return exact_title, strong_title, title_match, combined_text


def score_candidate(track: Track, candidate: Candidate) -> Candidate:
    """Pontua um único candidato em relação à `track` buscada.

    Retorna uma NOVA instância de `Candidate` (mesmos `title`/`url`/
    `channel`/`duration` do candidato recebido) com `score`/`reasons`
    recalculados — `Candidate` é frozen, então não é mutado in-place.

    Réplica de `score_candidate` em `search_resolution.py` (legado),
    exceto a comparação de duração esperada (omitida, ver docstring do
    módulo) e o parâmetro `prefer_official` (fixo via `PREFER_OFFICIAL`
    deste módulo, não recebido por parâmetro, ver DA-05).
    """
    reasons: list[str] = []
    score = 0.0

    exact_title, strong_title, title_match, combined_text = _title_match_flags(track, candidate)

    if exact_title:
        score += 55
        reasons.append("exact title match")
    elif strong_title:
        score += 35
        reasons.append("strong title overlap")
    elif title_match:
        score += 15
        reasons.append("partial title overlap")
    else:
        score -= 60
        reasons.append("title mismatch")

    artist_query = _normalize_text(track.first_artist)
    if artist_query and artist_query in combined_text:
        score += 20
        reasons.append("artist match")

    album_query = _normalize_text(track.album)
    if album_query and album_query in combined_text:
        score += 10
        reasons.append("album match")

    negative_hits = [term for term in NEGATIVE_TERMS if term in combined_text]
    if negative_hits:
        score -= 20 * len(negative_hits)
        reasons.append(f"negative terms: {', '.join(sorted(negative_hits))}")

    official_hits = [term for term in OFFICIAL_TERMS if term in combined_text]
    if PREFER_OFFICIAL and official_hits:
        score += 15
        reasons.append("official signal")

    return replace(candidate, score=score, reasons=reasons)


def is_acceptable_match(track: Track, scored_candidate: Candidate) -> bool:
    """Decide se `scored_candidate` (já pontuado) é "bom o suficiente".

    Replica a condição de `choose_best_candidate` no legado: o candidato
    precisa ter correspondência de título (`title_match`, recalculado aqui
    a partir de `track`/`scored_candidate`, já que `Candidate` não expõe
    esse campo publicamente — ver docstring do módulo) E score >=
    `MINIMUM_SCORE`.

    Usada por `AutomatedDownloadUseCase` (task-010) no caminho
    `smart_search=True`/`review_search=False`, para decidir entre baixar o
    melhor candidato ranqueado ou marcar a faixa como `UNRESOLVED`.
    """
    _, _, title_match, _ = _title_match_flags(track, scored_candidate)
    return title_match and scored_candidate.score >= MINIMUM_SCORE


def rank_candidates(track: Track, candidates: list[Candidate]) -> list[Candidate]:
    """Pontua e ordena `candidates` decrescentemente por score.

    Réplica de `rank_candidates` no legado. Implementa o método de mesmo
    nome do Port `SearchProvider` (`play_downloader/domain/ports/
    search_provider.py`) — `YtDlpSearchProvider.rank_candidates` (task-014)
    delega diretamente para esta função.
    """
    ranked = [score_candidate(track, candidate) for candidate in candidates]
    ranked.sort(key=lambda item: item.score, reverse=True)
    return ranked
