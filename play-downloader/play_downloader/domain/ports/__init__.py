"""Ports de domínio do `play_downloader`.

Contratos (`typing.Protocol`) que `application/` consome e `infrastructure/`
implementa. Nenhum Port importa de `application/`, `infrastructure/` ou
`ui/` em tempo de execução (regra de dependência, ver `docs/architecture.md`
Seção 3) — quando um Port precisa referenciar um tipo definido fora de
`domain/` apenas para anotação (ex: `DownloadArtifact`, de
`infrastructure/downloaders/`), o import correspondente é protegido por
`typing.TYPE_CHECKING`.
"""

from play_downloader.domain.ports.download_reporter import DownloadReporter
from play_downloader.domain.ports.metadata_writer import MetadataWriter
from play_downloader.domain.ports.playlist_parser import PlaylistParser
from play_downloader.domain.ports.review_reporter import ReviewReporter
from play_downloader.domain.ports.search_provider import SearchProvider
from play_downloader.domain.ports.track_downloader import TrackDownloader

__all__ = [
    "PlaylistParser",
    "MetadataWriter",
    "TrackDownloader",
    "SearchProvider",
    "DownloadReporter",
    "ReviewReporter",
]
