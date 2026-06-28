"""Port `DownloadReporter` - contrato de notificação/decisão da UI durante um download.

Este é o Port mais crítico do plano (ver DA-03, DA-09 e a Seção 5 completa,
"Contratos dos Ports do Domínio", em `agents/plan.md`) - é o contrato que o
`sdd-frontend-architect` consome para implementar `WebviewDownloadReporter`
(`play_downloader/ui/api/webview_download_reporter.py`, fora do escopo deste
módulo). `AutomatedDownloadUseCase` (task-010) depende exclusivamente desta
assinatura abstrata, nunca de uma implementação concreta - nenhuma referência
a `pywebview`, Qt ou qualquer mecanismo de transporte específico existe aqui.

Réplica, com a assinatura adaptada às Entities desta reescrita, do Protocol
legado `playlist_downloader/services/download_reporter.py`. O mecanismo de
bloqueio (callbacks que pausam a thread do caso de uso até o usuário
decidir) replica o comportamento já validado em
`playlist_downloader_ui/adapters/ui_download_reporter.py` (implementação
Qt), trocando apenas o transporte: Qt Signals → `window.evaluate_js` +
`CustomEvent` do DOM (DA-14), nunca importado por este módulo.

Sobre `DownloadSummary`: só é criado na task-010, em
`application/automated_download/download_summary.py` (DTO de agregação
específico daquele caso de uso, ver DA-07 - não é uma Entity de domínio
compartilhada). Este é o ÚNICO Port de `domain/ports/` que referencia um
tipo de `application/` - o import correspondente é protegido por
`typing.TYPE_CHECKING` (nunca em tempo de execução), exatamente como
`TrackDownloader` protege a referência a `DownloadArtifact` (de
`infrastructure/`, ver task-007). Nenhuma lógica de domínio instancia
`DownloadSummary` - é apenas o tipo de retorno de `on_collection_finished`,
descrito aqui só para análise estática de tipos.

Contrato de bloqueio (crítico para quem implementa este Port)
===============================================================

Os 9 métodos abaixo se dividem em duas categorias:

1. **7 notificações fire-and-forget** (`on_collection_started`,
   `on_track_started`, `on_track_skipped`, `on_track_downloaded`,
   `on_track_failed`, `on_track_unresolved`, `on_collection_finished`) -
   nunca bloqueiam a thread chamadora (a thread dedicada onde
   `AutomatedDownloadUseCase.execute(...)` roda). Apenas notificam a UI de
   um fato que já ocorreu; o caso de uso segue adiante imediatamente após a
   chamada retornar.

2. **2 callbacks bloqueantes** (`review_candidate`, `confirm_overwrite`) -
   pausam a thread do caso de uso até que uma resposta do usuário esteja
   disponível. Toda implementação concreta deste Port **deve** seguir,
   sem exceção, as 5 regras a seguir (replicando o nível de detalhe de
   `playlist_downloader_ui/adapters/ui_download_reporter.py`):

   **Regra 1 - três `threading.Event` distintos, nunca misturados.**
   Toda implementação mantém **três** `threading.Event` completamente
   independentes:

   - um Event de **abort**, recebido via construtor (nunca criado nem
     limpo pela própria implementação do Reporter - é compartilhado com
     quem inicia a thread do caso de uso, tipicamente a classe `Api` da
     camada de UI);
   - um Event de **resposta de revisão**, usado exclusivamente por
     `review_candidate`/o método que o libera (ex: `submit_review_response`);
   - um Event de **resposta de overwrite**, usado exclusivamente por
     `confirm_overwrite`/o método que o libera (ex:
     `submit_overwrite_decision`).

   Misturar qualquer um destes três Events é um antipadrão explicitamente
   proibido (ver `docs/details/forbidden-patterns.md`, "Misturar o
   `threading.Event` de abort com o `threading.Event` de resposta de
   revisão") - são três semânticas de resposta do usuário completamente
   distintas (abort entre faixas vs. resposta sobre um candidato específico
   vs. resposta sobre um conflito de arquivo específico) e podem, em
   teoria, ocorrer em sequências entrelaçadas; setar/limpar o Event errado
   cria uma condição de corrida em que liberar um libera o outro
   indevidamente.

   **Regra 2 - `_check_abort()` é a primeira ação de TODOS os 9 métodos.**
   Cada um dos 9 métodos deste Port verifica, como primeiríssima ação
   (antes de montar qualquer payload ou notificar a UI), se o Event de
   abort está setado (`abort_event.is_set()`). Se estiver, levanta
   `KeyboardInterrupt()` imediatamente, sem notificar a UI - sentinela de
   abort cooperativo que `AutomatedDownloadUseCase` já trata, interrompendo
   o loop principal de faixas e preservando o estado parcial já processado
   no `DownloadSummary` final (AC-05).

   **Regra 3 - ordem exata `wait()` → ler resposta → `clear()`.**
   `review_candidate`/`confirm_overwrite` seguem, sem exceção, esta
   sequência:

   1. checar abort (Regra 2);
   2. montar o payload a notificar a UI;
   3. disparar a notificação (ex: `window.evaluate_js`, fora deste Port);
   4. **bloquear** em `self._review_event.wait()` (ou
      `self._overwrite_event.wait()`);
   5. somente **depois** do `wait()` retornar, ler a resposta pendente
      armazenada internamente;
   6. **só então** chamar `.clear()` no Event correspondente.

   Nunca chamar `.clear()` antes do `wait()` retornar, e nunca ler a
   resposta pendente antes de `.clear()` ter sido chamado na ordem acima -
   inverter esta ordem reintroduz exatamente o deadlock documentado no
   precedente Qt (`ui_download_reporter.py`, comentário extenso sobre
   `clear()` vs. `wait()`): limpar o Event antes do `wait()` retornar pode
   apagar uma resposta que já tivesse sido submetida entre o disparo da
   notificação e o início do `wait()` (ou mesmo antes da chamada ao método
   bloqueante começar, caso extremo replicado pelo teste
   `test_submit_review_response_before_wait_does_not_hang` no legado),
   causando um `wait()` sem fim.

   **Regra 4 - o método de liberação é chamado por uma thread diferente.**
   O método que libera o Event (equivalente a `submit_review_response`/
   `submit_overwrite_decision`, expostos fora deste Port, tipicamente pela
   classe `Api` da UI) é **sempre** chamado por uma thread diferente da que
   está bloqueada em `wait()` - na implementação de referência (pywebview),
   a thread principal da aplicação, ao receber a chamada JS→Python. Nunca
   chamado pela própria thread do caso de uso, sob risco de deadlock
   permanente (a mesma thread não pode estar bloqueada em `wait()` e
   chamar `set()` ao mesmo tempo).

   **Regra 5 - o caso de uso roda em thread dedicada.**
   `AutomatedDownloadUseCase.execute(...)` (o único consumidor deste Port)
   é sempre executado em uma `threading.Thread` dedicada, nunca na thread
   principal da aplicação - responsabilidade de quem inicia essa thread
   (a classe `Api`, fora deste escopo), mas este Port é desenhado
   assumindo essa garantia: nenhum dos 9 métodos pode, em uma implementação
   correta, ser chamado pela thread principal da UI.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track

if TYPE_CHECKING:
    from pathlib import Path

    from play_downloader.application.automated_download.download_summary import (
        DownloadSummary,
    )


class DownloadReporter(Protocol):
    """Notifica progresso e solicita decisões do usuário durante um download.

    Implementado por `AutomatedDownloadUseCase` (Application) e consumido
    por uma implementação concreta de UI (ex: `WebviewDownloadReporter`,
    fora deste módulo). Ver o contrato de bloqueio completo na docstring do
    módulo - especialmente crítico para `review_candidate` e
    `confirm_overwrite`.
    """

    # --- 7 notificações fire-and-forget (nunca bloqueiam a thread chamadora) ---

    def on_collection_started(self, label: str, total_tracks: int) -> None:
        """Notifica o início do processamento de uma coleção de faixas."""
        ...

    def on_track_started(self, index: int, total_tracks: int, track: Track) -> None:
        """Notifica que o processamento de `track` começou."""
        ...

    def on_track_skipped(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        """Notifica que `track` foi pulada (`DownloadStatus.SKIPPED`), sem baixar."""
        ...

    def on_track_downloaded(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        """Notifica que `track` foi baixada com sucesso (`DownloadStatus.DOWNLOADED`)."""
        ...

    def on_track_failed(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        """Notifica que o processamento de `track` falhou (`DownloadStatus.FAILED`)."""
        ...

    def on_track_unresolved(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        """Notifica que nenhum candidato aceitável foi encontrado para `track`
        (`DownloadStatus.UNRESOLVED`)."""
        ...

    def on_collection_finished(self, summary: DownloadSummary) -> None:
        """Notifica o término do processamento da coleção, com o resumo final."""
        ...

    # --- 2 callbacks bloqueantes (ver Regras 1-5 na docstring do módulo) ---

    def review_candidate(
        self,
        track: Track,
        candidate_index: int,
        total_candidates: int,
        candidate: Candidate,
    ) -> ReviewAction:
        """Solicita ao usuário uma decisão sobre `candidate` para `track`.

        Bloqueia a thread chamadora até que uma resposta esteja disponível
        (Regra 3 da docstring do módulo). `ReviewAction.DOWNLOAD` baixa o
        candidato atual e avança a faixa; `NEXT` mantém a faixa atual e
        avança para o próximo candidato ranqueado; `SKIP` descarta a faixa
        atual sem baixar; `ABORT` é tratado pelo caso de uso como sinal
        equivalente ao Event de abort setado (levanta `KeyboardInterrupt`),
        mas BR-005 determina que nenhuma implementação de UI desta sprint
        deve, de fato, emitir `ABORT` a partir do painel de Revisão (o
        membro existe apenas por completude de contrato com o `Literal`
        legado).
        """
        ...

    def confirm_overwrite(self, track: Track, existing_path: Path) -> OverwriteDecision:
        """Solicita ao usuário a decisão sobre sobrescrever `existing_path`.

        Bloqueia a thread chamadora até que uma resposta esteja disponível
        (Regra 3 da docstring do módulo). Chamado por `AutomatedDownloadUseCase`
        quando `TrackDownloader.resolve_target_path` aponta para um arquivo
        já existente e nenhuma decisão `REPLACE_ALWAYS` anterior já foi
        registrada na mesma execução (DA-09, AC-04) - quando isso ocorre, o
        caso de uso nunca mais invoca este método pelo restante daquela
        chamada de `execute(...)`, assumindo `OverwriteDecision.REPLACE`
        automaticamente.
        """
        ...
