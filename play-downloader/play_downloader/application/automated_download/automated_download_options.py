"""Options do caso de uso de Download Automatizado.

Ver DA-04 em `agents/plan.md`: exatamente os 6 campos abaixo, sem nenhum
campo de busca manual (título/artista/álbum/posição/URL — ver BR-020,
BR-021, BR-022) e sem paginação compartilhada com outros modos (BR-010).
`prefer_official` não é um campo deste Options - é uma constante fixa dentro
de `infrastructure/search/heuristic_scorer.py` (task-013).
"""

from __future__ import annotations

from dataclasses import dataclass

from play_downloader.domain.errors.invalid_options_error import InvalidOptionsError


@dataclass(frozen=True, slots=True)
class AutomatedDownloadOptions:
    """Opções de configuração do modo Download Automatizado.

    Validado em `__post_init__` (não em um método `validate()` externo) para
    garantir que uma instância inválida nunca exista, conforme
    `docs/details/code-patterns.md` ("cada caso de uso valida seu próprio
    Options... antes de iniciar a execução").
    """

    overwrite: bool = False
    smart_search: bool = False
    review_search: bool = False
    candidate_count: int = 10
    page_size: int | None = None
    page_offset: int = 0

    def __post_init__(self) -> None:
        if self.review_search and not self.smart_search:
            raise InvalidOptionsError(
                "review_search=True exige smart_search=True (BR-002)"
            )

        if self.page_offset < 0:
            raise InvalidOptionsError("page_offset nao pode ser negativo")

        if self.page_size is not None and self.page_size <= 0:
            raise InvalidOptionsError("page_size deve ser maior que zero quando informado")
