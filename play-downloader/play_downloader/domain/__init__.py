"""Camada de domínio do `play_downloader`.

Contém as regras de negócio puras da aplicação: Entities, Ports (`typing.Protocol`)
e a hierarquia de erros de domínio (`domain/errors/`). Nunca importa de
`application/`, `infrastructure/` ou `ui/` (regra de dependência, ver
`docs/architecture.md` Seção 3).
"""
