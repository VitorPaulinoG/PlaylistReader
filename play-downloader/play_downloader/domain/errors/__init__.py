"""Hierarquia de erros de domínio do `play_downloader`.

Toda exceção de domínio estende `DomainError`. Casos de uso (`application/`)
deixam `DomainError` propagar — não a capturam para "engolir" silenciosamente
(ver `docs/details/code-patterns.md`). Erros de infraestrutura (ex: falha de
rede do `yt-dlp`, YAML malformado) são convertidos para uma subclasse de
`DomainError` dentro do próprio adapter de Infrastructure antes de propagar.
"""

from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.domain.errors.invalid_options_error import InvalidOptionsError
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError
from play_downloader.domain.errors.search_resolution_error import SearchResolutionError

__all__ = [
    "DomainError",
    "DownloadError",
    "SearchResolutionError",
    "PlaylistParseError",
    "InvalidOptionsError",
]
