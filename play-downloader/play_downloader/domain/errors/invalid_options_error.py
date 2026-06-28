"""Erro levantado quando as opções de um caso de uso são inválidas."""

from play_downloader.domain.errors.domain_error import DomainError


class InvalidOptionsError(DomainError):
    """Levantado quando um objeto de Options de caso de uso é inválido.

    Levantado em `__post_init__` do respectivo `*Options` (ex:
    `AutomatedDownloadOptions`), garantindo que uma instância inválida nunca
    exista (ver `docs/details/code-patterns.md`).
    """
