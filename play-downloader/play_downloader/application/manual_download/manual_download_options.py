"""Options do caso de uso de Download Manual.

Contém apenas os campos válidos para o modo manual: sem paginação
(`page_size`/`page_offset` são exclusivos do Download Automatizado — BR-022)
e sem campos de busca por URL direta (tratado como atributo de `Track` —
BR-020, BR-021).
"""

from __future__ import annotations

from dataclasses import dataclass

from play_downloader.domain.errors.invalid_options_error import InvalidOptionsError


@dataclass(frozen=True, slots=True)
class ManualDownloadOptions:
    """Opções de configuração do modo Download Manual.

    Validado em `__post_init__` (não em um método `validate()` externo) para
    garantir que uma instância inválida nunca exista, conforme
    `docs/details/code-patterns.md` ("cada caso de uso valida seu próprio
    Options... antes de iniciar a execução").
    """

    smart_search: bool = False
    review_search: bool = False
    overwrite: bool = False
    candidate_count: int = 10

    def __post_init__(self) -> None:
        if self.review_search and not self.smart_search:
            raise InvalidOptionsError(
                "review_search=True exige smart_search=True (BR-002)"
            )
