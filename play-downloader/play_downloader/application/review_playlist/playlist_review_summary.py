"""DTO `PlaylistReviewSummary` - resultado agregado de uma execução de `ReviewPlaylistUseCase`.

Vive deliberadamente em `application/review_playlist/`, **não** em
`domain/entities/` (análogo a `DownloadSummary` em
`application/automated_download/download_summary.py`): é um DTO de agregação
específico deste caso de uso, calculado a partir de `list[Track]` faltantes,
não um conceito de domínio compartilhado entre as features de `docs/specs.md`.

`domain/ports/review_reporter.py` referencia este tipo apenas sob
`typing.TYPE_CHECKING` (como parâmetro de `on_review_finished`), nunca em
tempo de execução — mesmo padrão de `DownloadReporter` com `DownloadSummary`.

NÃO confundir com `ReviewResult` (`domain/entities/review_result.py`), que
modela o resultado por-faixa (track: Track, found: bool) e não é usado
por este use case (ver plan.md Q-02).
"""

from __future__ import annotations

from dataclasses import dataclass

from play_downloader.domain.entities.track import Track


@dataclass(frozen=True, slots=True)
class PlaylistReviewSummary:
    """Resumo final da revisão de uma playlist contra um diretório de áudio.

    `missing_tracks` contém apenas as faixas declaradas no YAML para as
    quais nenhum arquivo de áudio com nome correspondente foi encontrado
    no diretório de saída.

    As propriedades `missing_count` e `found_count` são derivadas de
    `missing_tracks` e `total_tracks` — nunca armazenadas redundantemente.
    """

    playlist_name: str
    total_tracks: int
    missing_tracks: list[Track]

    @property
    def missing_count(self) -> int:
        """Quantidade de faixas não encontradas no diretório de saída."""
        return len(self.missing_tracks)

    @property
    def found_count(self) -> int:
        """Quantidade de faixas encontradas no diretório de saída."""
        return self.total_tracks - self.missing_count
