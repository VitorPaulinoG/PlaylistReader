"""`AppApi` - coordenador único registrado como `js_api=` na janela pywebview.

Agrega `AutomatedDownloadApi` e `ManualDownloadApi` como sub-apis e expõe
todos os seus métodos de forma plana ao JS via pywebview (Q-01 do
`agents/plan.md`). A delegação plana é necessária porque pywebview >=5
expõe ao JS apenas os métodos diretos do objeto `js_api=`, não os de
sub-objetos aninhados — namespaces não funcionariam sem modificação do JS
gerado pela lib (ver Seção 2, Q-01 do `agents/plan.md`).

Mantém compatibilidade com o Sprint 1 sem nenhuma modificação no JS
existente: os nomes `choose_yaml_file`, `load_playlist`, `start_download`,
`abort`, `choose_output_dir`, `submit_review_response` e
`submit_overwrite_decision` são idênticos ao que `automated-download.js` e
`review-panel.js` já chamam via `pywebview.api.*`.

Métodos exclusivos do modo manual são prefixados com `manual_`
(`manual_start_download`, `manual_abort`) para evitar colisão de nomes.

Implementa também o mecanismo de handoff "Melhorar Busca" (Q-02): ao
clicar "Melhorar Busca" no painel F, a thread do caso de uso original
permanece bloqueada em `WebviewDownloadReporter.review_candidate()`.
`trigger_improve_search` armazena o reporter pausado em
`_paused_for_improve_search` e despacha o evento JS para pré-preencher o
formulário manual. Após o download manual concluir, `notify_manual_download_complete`
libera a thread original com `ReviewAction.NEXT`.

Regra crítica (`docs/details/forbidden-patterns.md`, "lógica de negócio nas
classes Api"): esta classe é apenas um coordenador de delegação e roteamento,
sem nenhuma lógica de negócio. Toda lógica vive nos sub-apis ou nos casos
de uso.
"""

from __future__ import annotations

import json as _json
from typing import TYPE_CHECKING, Callable

import webview

from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.ui.api.automated_download_api import AutomatedDownloadApi
from play_downloader.ui.api.manual_download_api import ManualDownloadApi
from play_downloader.ui.api.review_playlist_api import ReviewPlaylistApi

if TYPE_CHECKING:
    from play_downloader.ui.api.webview_download_reporter import WebviewDownloadReporter


class AppApi:
    """Único objeto registrado como `js_api=` na janela pywebview.

    Agrega `AutomatedDownloadApi` e `ManualDownloadApi` já construídas via
    construtor (DI manual - não instancia nenhuma delas aqui). Expõe ao
    JS todos os métodos das sub-apis de forma plana, mais os métodos do
    mecanismo de handoff "Melhorar Busca".

    A instância de `AppApi` deve ser criada em `webview_app.py`, que é o
    ponto de composição do projeto (ver `docs/architecture.md`, Seção 3).
    """

    def __init__(
        self,
        window_provider: Callable[[], webview.Window],
        automated: AutomatedDownloadApi,
        manual: ManualDownloadApi,
        review: ReviewPlaylistApi,
    ) -> None:
        self._window_provider = window_provider
        self._automated = automated
        self._manual = manual
        self._review = review
        self._paused_for_improve_search: WebviewDownloadReporter | None = None

    # --- Delegações ao AutomatedDownloadApi (nomes originais — compat Sprint 1) ---

    def choose_yaml_file(self) -> str | None:
        """Delega para `AutomatedDownloadApi.choose_yaml_file()`.

        Mantém o nome original para compatibilidade com `automated-download.js`
        do Sprint 1 sem nenhuma modificação no lado JS.
        """
        return self._automated.choose_yaml_file()

    def load_playlist(self, yaml_path: str) -> dict:
        """Delega para `AutomatedDownloadApi.load_playlist(yaml_path)`."""
        return self._automated.load_playlist(yaml_path)

    def start_download(self, form_data: dict) -> None:
        """Delega para `AutomatedDownloadApi.start_download(form_data)`."""
        self._automated.start_download(form_data)

    def abort(self) -> None:
        """Delega para `AutomatedDownloadApi.abort()`."""
        self._automated.abort()

    def choose_output_dir(self) -> str | None:
        """Delega para `AutomatedDownloadApi.choose_output_dir()`.

        Reutilizado tanto pela aba Download Automatizado quanto pela aba
        Download Manual (via `pywebview.api.choose_output_dir()`). A
        implementação real do diálogo nativo vive em `AutomatedDownloadApi`,
        e não precisa ser duplicada no `ManualDownloadApi`.
        """
        return self._automated.choose_output_dir()

    # --- Delegações ao ManualDownloadApi (prefixo manual_) ---

    def manual_start_download(self, form_data: dict) -> None:
        """Delega para `ManualDownloadApi.start_download(form_data)`."""
        self._manual.start_download(form_data)

    def manual_abort(self) -> None:
        """Delega para `ManualDownloadApi.abort()`."""
        self._manual.abort()

    # --- Delegações ao ReviewPlaylistApi (prefixo review_) ---

    def review_start(self, form_data: dict) -> None:
        """Delega para `ReviewPlaylistApi.start_review(form_data)`.

        Nome `review_start` segue o padrão `{feature}_{action}` — consistente
        com `manual_start_download` e `manual_abort`.
        """
        self._review.start_review(form_data)

    # --- Roteamento de decisões (Q-01) ---

    def submit_review_response(self, action: str) -> None:
        """Roteia para o sub-api com `active_reporter` ativo (Q-01).

        Usa a lógica "automatizado primeiro": se `_automated.active_reporter`
        não for `None`, roteia para ele; caso contrário, roteia para
        `_manual`. Quando nenhum download está ativo, o roteamento vai para
        `_manual` que trata o caso no-op (sem reporter ativo — loga warning
        sem propagar exceção).

        Esta delegação é necessária porque o JS não sabe qual sub-api tem
        o reporter ativo quando o painel F despacha uma ação de revisão.
        """
        target = self._automated if self._automated.active_reporter else self._manual
        target.submit_review_response(action)

    def submit_overwrite_decision(self, decision: str) -> None:
        """Roteia para o sub-api com `active_reporter` ativo (Q-01).

        Mesma lógica de roteamento que `submit_review_response`: automatizado
        primeiro, manual como fallback.
        """
        target = self._automated if self._automated.active_reporter else self._manual
        target.submit_overwrite_decision(decision)

    # --- Mecanismo de handoff "Melhorar Busca" (Q-02) ---

    def _dispatch(self, event_name: str, payload: dict) -> None:
        """Despacha um `CustomEvent` para o DOM via `evaluate_js`.

        Emite `playDownloader:<event_name>` com `detail = payload` como
        evento no `document`, seguindo o mesmo padrão de todos os eventos
        que `WebviewDownloadReporter` já despacha para o JS (ex:
        `playDownloader:collectionStarted`, `playDownloader:trackStarted`).
        """
        self._window_provider().evaluate_js(
            f"document.dispatchEvent(new CustomEvent('playDownloader:{event_name}', "
            f"{{ detail: {_json.dumps(payload)} }}))"
        )

    def trigger_improve_search(self, payload: dict) -> None:
        """Inicia o handoff "Melhorar Busca" (Q-02).

        Armazena o reporter da thread pausada em `_paused_for_improve_search`
        e despacha o evento `playDownloader:improveSearchRequested` para o
        DOM para que o JS pré-preencha o formulário da aba Download Manual.

        CRÍTICO: NÃO chama `submit_review_response` — a thread original
        permanece bloqueada em `WebviewDownloadReporter.review_candidate()`
        aguardando `_review_event.wait()`. A thread é liberada apenas quando
        `notify_manual_download_complete()` for chamado após o download
        manual concluir.

        `_paused_for_improve_search` pode apontar para o reporter do Download
        Automatizado ou do Download Manual (se "Melhorar Busca" for acionado
        durante a revisão de um Download Manual). O mecanismo é agnóstico ao
        contexto.
        """
        self._paused_for_improve_search = (
            self._automated.active_reporter or self._manual.active_reporter
        )
        self._dispatch("improveSearchRequested", payload)

    def notify_manual_download_complete(self) -> None:
        """Libera a thread pausada pelo handoff "Melhorar Busca" (Q-02).

        Chama `submit_review_response(ReviewAction.NEXT)` no reporter
        pausado em `_paused_for_improve_search`, liberando a thread original
        que estava bloqueada em `WebviewDownloadReporter.review_candidate()`.

        `ReviewAction.NEXT` é enviado independentemente de o download manual
        ter concluído com sucesso, sem resultado ou sido abortado — a
        semântica é "continue com o próximo candidato" (ver Q-03 do
        `agents/plan.md` para justificativa).

        Limpa `_paused_for_improve_search = None` após liberar a thread.
        No-op silencioso se `_paused_for_improve_search` for `None`
        (situação normal quando nenhum handoff está ativo).
        """
        if self._paused_for_improve_search is not None:
            self._paused_for_improve_search.submit_review_response(ReviewAction.NEXT)
            self._paused_for_improve_search = None
