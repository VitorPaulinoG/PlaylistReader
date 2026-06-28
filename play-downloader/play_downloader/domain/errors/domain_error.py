"""Erro base de toda exceção de domínio em `play_downloader`."""


class DomainError(Exception):
    """Base de toda exceção de domínio em `play_downloader`.

    Toda subclasse herda o comportamento padrão de `Exception` (mensagem via
    `Exception.__init__`), sem payload de dados estruturado. Nunca instanciar
    `DomainError` diretamente para sinalizar um erro real de negócio — usar
    sempre uma das subclasses específicas (`DownloadError`,
    `SearchResolutionError`, `PlaylistParseError`, `InvalidOptionsError`).
    """
