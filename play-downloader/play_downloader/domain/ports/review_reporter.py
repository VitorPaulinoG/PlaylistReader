"""Port `ReviewReporter` - contrato de notificação da UI durante uma revisão de playlist.

Apenas notificações fire-and-forget — sem callbacks bloqueantes. Esta feature
não tem interação do usuário durante a execução (ver plan.md Q-03 e Seção 2.1):
o scan do diretório é completamente automático, sem pausa para decisão por faixa.

`PlaylistReviewSummary` é importada apenas sob `TYPE_CHECKING` — mesmo padrão
de `DownloadReporter` com `DownloadSummary` em `domain/ports/download_reporter.py`.
Nenhuma lógica de domínio instancia `PlaylistReviewSummary` — é apenas o tipo
do parâmetro de `on_review_finished`, descrito aqui apenas para análise estática
de tipos.

Sem `abort_event` — ausência intencional neste sprint. Abort está fora de escopo
conforme `agents/spec.md` Seção 10 (ver plan.md Q-03).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from play_downloader.application.review_playlist.playlist_review_summary import (
        PlaylistReviewSummary,
    )


class ReviewReporter(Protocol):
    """Notifica progresso da revisão de playlist à camada de UI.

    Todos os métodos são fire-and-forget — nunca bloqueiam a thread chamadora
    (a thread dedicada onde `ReviewPlaylistUseCase.execute()` roda). A UI
    recebe as notificações via `window.evaluate_js` no adapter concreto
    (`WebviewReviewReporter`), mas este Port não conhece esse detalhe de
    transporte.
    """

    def on_review_started(self, playlist_name: str, total_tracks: int) -> None:
        """Notifica o início da revisão da playlist.

        Chamado após o parse do YAML e a validação do diretório, imediatamente
        antes do scan dos arquivos de áudio — o frontend recebe este evento e
        desabilita o botão 'Revisar' enquanto a execução está em andamento.
        """
        ...

    def on_review_finished(self, summary: "PlaylistReviewSummary") -> None:
        """Notifica a conclusão bem-sucedida da revisão, com o resumo final.

        `summary.missing_tracks` contém as faixas não encontradas no diretório;
        `summary.found_count` é o complemento em relação a `summary.total_tracks`.
        """
        ...

    def on_review_error(self, message: str) -> None:
        """Notifica que a revisão falhou com um erro de domínio.

        Chamado pela camada `ui/api/` (não pelo use case) ao capturar
        `DomainError` no `_run_use_case` — o use case deixa a exceção propagar,
        e o adapter de UI a traduz em este evento para o frontend.
        """
        ...
