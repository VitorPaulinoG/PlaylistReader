"""Enum `ReviewAction` - decisão do usuário ao revisar um `Candidate`.

Substitui o `Literal["download", "next", "skip", "abort"]` usado em
`playlist_downloader/services/download_reporter.py` (legado) por um `Enum`
de domínio, ganhando exaustividade em type-checking estático sem custo de
serialização (`ReviewAction.DOWNLOAD.value == "download"`, consumido pelo
futuro `WebviewDownloadReporter` via `window.evaluate_js`). Ver DA-03 em
`agents/plan.md`.

`ABORT` existe por paridade de contrato com o Literal legado, mas BR-005
determina que o painel de Revisão nunca expõe um botão de Abortar - nenhuma
implementação de UI desta sprint deve, de fato, emitir `ReviewAction.ABORT`.
O domínio apenas sabe tratar esse valor caso chegue (`AutomatedDownloadUseCase`
trata o caso levantando `KeyboardInterrupt`, ver task-010).
"""

from __future__ import annotations

from enum import Enum


class ReviewAction(Enum):
    """Decisão do usuário sobre o candidato atual no painel de Revisão.

    - `DOWNLOAD`: baixa o candidato atual e avança para a próxima faixa.
    - `NEXT`: mantém a faixa atual e exibe o próximo candidato ranqueado.
    - `SKIP`: descarta a faixa atual (sem baixar) e avança.
    - `ABORT`: sinal equivalente ao `abort_event` setado (levanta
      `KeyboardInterrupt` dentro do caso de uso); não exposto pela UI nesta
      sprint (BR-005), mantido por completude de contrato.
    """

    DOWNLOAD = "download"
    NEXT = "next"
    SKIP = "skip"
    ABORT = "abort"
