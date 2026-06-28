"""Erro levantado quando o download efetivo de uma faixa falha."""

from play_downloader.domain.errors.domain_error import DomainError


class DownloadError(DomainError):
    """Levantado quando o download de uma faixa falha (ex: falha do `yt-dlp`).

    Capturado pontualmente, por faixa, dentro de `AutomatedDownloadUseCase`
    para marcar a faixa como `DownloadStatus.FAILED` sem interromper o
    processamento das demais faixas da playlist.
    """
