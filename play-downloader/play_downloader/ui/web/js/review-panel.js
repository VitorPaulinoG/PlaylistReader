/**
 * review-panel.js
 *
 * Modulo independente (DA-12: JS puro, sem framework/bundler) responsavel
 * pelo painel F (`#panel-f`, `index.html`) - candidato atual da Busca
 * Heuristica com Revisao (AC-02).
 *
 * Escuta o evento `CustomEvent` despachado por
 * `WebviewDownloadReporter.review_candidate` via `window.evaluate_js`
 * (DA-14, transporte Python -> JS):
 *   - `playDownloader:candidateReady` -> exibe o painel F e popula os 6
 *     campos de informacao a partir do payload de `CandidateViewModel.
 *     from_candidate` (track_title, track_artists, candidate_index,
 *     total_candidates, title, url, channel, duration_formatted, score,
 *     reasons).
 *
 * Os 3 botoes reais de decisao (Confirmar/Proximo/Pular) chamam
 * `pywebview.api.submit_review_response('download'|'next'|'skip')` e, na
 * sequencia, ocultam novamente o painel F - ele permanece oculto entre uma
 * resposta e a chegada do proximo candidato (BR-006), sem nunca fechar ou
 * reabrir um dialog (e um painel sempre presente no layout, apenas com
 * visibilidade alternada via ".is-hidden").
 *
 * "Melhorar Busca" e habilitado via initReviewPanel() (AC-04, task-013).
 * Ao ser clicado: salva _originTab, oculta o painel F, chama
 * api.trigger_improve_search com o payload da musica atual, e troca para
 * a aba 'manual-download' (AC-05). Ao receber
 * playDownloaderInternal:improveSearchComplete, retorna para _originTab
 * (AC-06).
 *
 * NUNCA conecta nenhum botao deste painel a uma acao de abort (BR-005) -
 * nenhuma string "abort" e enviada a `submit_review_response` a partir
 * deste modulo, mesmo que o Enum `ReviewAction.ABORT` exista no Backend.
 */

let _currentPayload = null;
let _originTab = null;

const PANEL_F_ID = "panel-f";
const PANEL_F_TRACK_TITLE_ID = "panel-f-track-title";
const PANEL_F_CANDIDATE_POSITION_ID = "panel-f-candidate-position";
const PANEL_F_CANDIDATE_TITLE_ID = "panel-f-candidate-title";
const PANEL_F_CANDIDATE_URL_ID = "panel-f-candidate-url";
const PANEL_F_CANDIDATE_CHANNEL_ID = "panel-f-candidate-channel";
const PANEL_F_CANDIDATE_DURATION_ID = "panel-f-candidate-duration";
const PANEL_F_CANDIDATE_SCORE_ID = "panel-f-candidate-score";
const PANEL_F_REASONS_LIST_ID = "panel-f-reasons-list";
const PANEL_F_CONFIRM_BUTTON_ID = "panel-f-confirm-button";
const PANEL_F_NEXT_BUTTON_ID = "panel-f-next-button";
const PANEL_F_IMPROVE_SEARCH_BUTTON_ID = "panel-f-improve-search-button";
const PANEL_F_SKIP_BUTTON_ID = "panel-f-skip-button";

/** Aguarda `pywebview` injetar `window.pywebview.api` antes de usa-lo. */
function getApi() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

/** Exibe o painel F (remove ".is-hidden") - chamado ao receber candidateReady. */
function showReviewPanel() {
  const panel = document.getElementById(PANEL_F_ID);
  if (panel) {
    panel.classList.remove("is-hidden");
  }
}

/**
 * Oculta o painel F (BR-006) - chamado apos qualquer uma das 3 respostas
 * reais (Confirmar/Proximo/Pular). O painel permanece oculto ate o proximo
 * `playDownloader:candidateReady` chegar, evitando exibir dados obsoletos
 * de um candidato ja respondido.
 */
function hideReviewPanel() {
  const panel = document.getElementById(PANEL_F_ID);
  if (panel) {
    panel.classList.add("is-hidden");
  }
}

/** Popula a lista de motivos (`#panel-f-reasons-list`) a partir de `reasons`. */
function renderReasons(reasons) {
  const reasonsList = document.getElementById(PANEL_F_REASONS_LIST_ID);
  if (!reasonsList) {
    return;
  }

  reasonsList.replaceChildren();

  const items = Array.isArray(reasons) ? reasons : [];
  items.forEach((reason) => {
    const item = document.createElement("li");
    item.textContent = reason;
    reasonsList.appendChild(item);
  });
}

/**
 * Popula os campos de informacao do painel F a partir do payload de
 * `CandidateViewModel.from_candidate` (track_title, track_artists,
 * candidate_index, total_candidates, title, url, channel,
 * duration_formatted, score, reasons) e salva o payload em _currentPayload
 * para uso posterior no handler de 'Melhorar Busca'.
 */
function renderCandidate(payload) {
  const trackTitleElement = document.getElementById(PANEL_F_TRACK_TITLE_ID);
  if (trackTitleElement) {
    trackTitleElement.textContent = payload.track_title ?? "";
  }

  const positionElement = document.getElementById(PANEL_F_CANDIDATE_POSITION_ID);
  if (positionElement) {
    const candidateIndex = payload.candidate_index;
    const totalCandidates = payload.total_candidates;
    positionElement.textContent =
      candidateIndex != null && totalCandidates != null
        ? `Candidato ${candidateIndex} de ${totalCandidates}`
        : "";
  }

  const titleElement = document.getElementById(PANEL_F_CANDIDATE_TITLE_ID);
  if (titleElement) {
    titleElement.textContent = payload.title ?? "";
  }

  const urlElement = document.getElementById(PANEL_F_CANDIDATE_URL_ID);
  if (urlElement) {
    urlElement.value = payload.url ?? "";
  }

  const channelElement = document.getElementById(PANEL_F_CANDIDATE_CHANNEL_ID);
  if (channelElement) {
    channelElement.textContent = payload.channel ?? "";
  }

  const durationElement = document.getElementById(PANEL_F_CANDIDATE_DURATION_ID);
  if (durationElement) {
    durationElement.textContent = payload.duration_formatted ?? "";
  }

  const scoreElement = document.getElementById(PANEL_F_CANDIDATE_SCORE_ID);
  if (scoreElement) {
    scoreElement.textContent = payload.score ?? "";
  }

  renderReasons(payload.reasons);

  _currentPayload = payload;
}

/**
 * Envia a resposta do usuario via `pywebview.api.submit_review_response(...)`
 * e oculta o painel F imediatamente (BR-006) - nunca aguarda a resposta do
 * Backend antes de ocultar (fire-and-forget do ponto de vista do JS).
 */
function submitReviewResponse(action) {
  const api = getApi();
  if (api) {
    api.submit_review_response(action);
  }
  hideReviewPanel();
}

/**
 * Handler nomeado para o evento `playDownloader:candidateReady`.
 * Extraido como funcao nomeada para permitir remocao via removeEventListener
 * em _resetForTests (isolamento entre testes).
 */
function _handleCandidateReady(event) {
  const payload = event.detail;
  renderCandidate(payload);
  showReviewPanel();
}

/**
 * Handler nomeado para o evento `playDownloaderInternal:improveSearchComplete`.
 * Extraido como funcao nomeada para permitir remocao via removeEventListener
 * em _resetForTests (isolamento entre testes).
 * Retorna a aba original apos conclusao do download manual (AC-06).
 */
function _handleImproveSearchComplete() {
  if (_originTab) {
    const originTabBtn = document.querySelector(`[data-tab="${_originTab}"]`);
    if (originTabBtn) originTabBtn.click();
    _originTab = null;
  }
}

function initReviewPanel() {
  document.addEventListener("playDownloader:candidateReady", _handleCandidateReady);

  const confirmButton = document.getElementById(PANEL_F_CONFIRM_BUTTON_ID);
  if (confirmButton) {
    confirmButton.addEventListener("click", () => submitReviewResponse("download"));
  }

  const nextButton = document.getElementById(PANEL_F_NEXT_BUTTON_ID);
  if (nextButton) {
    nextButton.addEventListener("click", () => submitReviewResponse("next"));
  }

  const skipButton = document.getElementById(PANEL_F_SKIP_BUTTON_ID);
  if (skipButton) {
    skipButton.addEventListener("click", () => submitReviewResponse("skip"));
  }

  // Habilitar o botao 'Melhorar Busca' (AC-04): o HTML o entrega com disabled
  // para garantir degradacao graceful caso o JS nao carregue; o JS remove o
  // atributo ao inicializar para ativa-lo. NUNCA conectar a abort (BR-005).
  const improveSearchButton = document.getElementById(
    PANEL_F_IMPROVE_SEARCH_BUTTON_ID
  );
  if (improveSearchButton) {
    improveSearchButton.removeAttribute("disabled");
  }

  if (improveSearchButton) {
    improveSearchButton.addEventListener("click", () => {
      if (!_currentPayload) return;
      const api = getApi();
      if (!api) return;

      // Registrar aba de origem para retorno (AC-06)
      const activeTabBtn = document.querySelector(".tab-nav__tab--active");
      _originTab = activeTabBtn
        ? activeTabBtn.dataset.tab
        : "automated-download";

      // Payload com dados da musica atual (BR-007)
      // Graceful degradation: track_artists pode ser undefined se task-005
      // Parte C nao estiver disponivel; nesse caso artists fica vazio.
      const payload = {
        title: _currentPayload.track_title ?? "",
        artists: Array.isArray(_currentPayload.track_artists)
          ? _currentPayload.track_artists
          : [],
      };

      hideReviewPanel();
      api.trigger_improve_search(payload);

      // Trocar para aba Download Manual (BR-007)
      const manualTabBtn = document.querySelector(
        '[data-tab="manual-download"]'
      );
      if (manualTabBtn) manualTabBtn.click();
    });
  }

  // Retornar a aba original apos conclusao do download manual (AC-06)
  document.addEventListener(
    "playDownloaderInternal:improveSearchComplete",
    _handleImproveSearchComplete
  );
}

document.addEventListener("DOMContentLoaded", initReviewPanel);

// ---------------------------------------------------------------------------
// Exportacoes para testes unitarios (mesmo padrao de manual-download.js)
// ---------------------------------------------------------------------------
export {
  initReviewPanel,
  renderCandidate,
  showReviewPanel,
  hideReviewPanel,
  submitReviewResponse,
  getApi,
};

/**
 * Reseta o estado do modulo e remove listeners de documento.
 * Uso exclusivo em testes de unidade para garantir isolamento entre casos.
 * @internal
 */
export function _resetForTests() {
  _currentPayload = null;
  _originTab = null;
  document.removeEventListener(
    "playDownloader:candidateReady",
    _handleCandidateReady
  );
  document.removeEventListener(
    "playDownloaderInternal:improveSearchComplete",
    _handleImproveSearchComplete
  );
}
