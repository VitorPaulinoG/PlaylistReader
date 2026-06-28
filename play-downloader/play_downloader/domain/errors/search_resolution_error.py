"""Erro levantado quando a busca por candidatos de uma faixa falha."""

from play_downloader.domain.errors.domain_error import DomainError


class SearchResolutionError(DomainError):
    """Levantado quando a busca de candidatos para uma faixa falha.

    Distinto de `DownloadError`: sinaliza falha na etapa de busca/resolução
    (ex: `yt-dlp` não retorna candidatos válidos), não na etapa de download
    efetivo do arquivo.
    """
