"""Camada de aplicação do `play_downloader`.

Orquestra a camada de domínio (`domain/`) através dos Ports, sem nunca
instanciar implementações concretas de `infrastructure/` diretamente (regra
de dependência, ver `docs/architecture.md` Seção 3). Cada caso de uso tem seu
próprio tipo de Options, contendo apenas os campos válidos para aquele modo
(proibido um único Options compartilhado por mais de um caso de uso — ver
`docs/details/forbidden-patterns.md`).
"""
