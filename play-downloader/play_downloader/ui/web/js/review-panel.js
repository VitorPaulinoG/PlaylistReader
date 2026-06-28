/**
 * review-panel.js
 *
 * Modulo independente (DA-12: JS puro, sem framework/bundler) responsavel
 * pelo painel F (`#panel-f`, `index.html`, task-019) - candidato atual da
 * Busca Heuristica com Revisao (AC-02).
 *
 * Escuta o evento `CustomEvent` despachado por
 * `WebviewDownloadReporter.review_candidate` via `window.evaluate_js`
 * (DA-14, transporte Python -> JS):
 *   - `playDownloader:candidateReady` -> exibe o painel F e popula os 6
 *     campos de informacao a partir do payload de `CandidateViewModel.
 *     from_candidate` (track_title, candidate_index, total_candidates,
 *     title, url, channel, duration_formatted, score, reasons).
 *
 * Os 3 botoes reais de decisao (Confirmar/Proximo/Pular) chamam
 * `pywebview.api.submit_review_response('download'|'next'|'skip')` e, na
 * sequencia, ocultam novamente o painel F - ele permanece oculto entre uma
 * resposta e a chegada do proximo candidato (BR-006), sem nunca fechar ou
 * reabrir um dialog (e um painel sempre presente no layout, apenas com
 * visibilidade alternada via ".is-hidden").
 *
 * "Melhorar Busca" permanece desabilitado no HTML (task-019, AC-07) - o
 * handler conectado aqui e apenas defensivo (nunca deve disparar, pois o
 * atributo "disabled" do proprio elemento ja impede o clique) e jamais
 * chama `pywebview.api` nem troca de aba.
 *
 * NUNCA conecta nenhum botao deste painel a uma acao de abort (BR-005) -
 * nenhuma string "abort" e enviada a `submit_review_response` a partir
 * deste modulo, mesmo que o Enum `ReviewAction.ABORT` exista no Backend.
 */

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
 * `CandidateViewModel.from_candidate` (track_title, candidate_index,
 * total_candidates, title, url, channel, duration_formatted, score,
 * reasons).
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

function initReviewPanel() {
  document.addEventListener("playDownloader:candidateReady", (event) => {
    const payload = event.detail;
    renderCandidate(payload);
    showReviewPanel();
  });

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

  // "Melhorar Busca" permanece "disabled" no HTML (task-019, AC-07) - este
  // handler e apenas defensivo e NUNCA chama pywebview.api nem troca de aba,
  // mantendo o evento "reconhecido pela interface" sem handoff real nesta
  // sprint (Q-01, Sprint 2). NUNCA conectar a nenhuma acao de abort (BR-005).
  const improveSearchButton = document.getElementById(
    PANEL_F_IMPROVE_SEARCH_BUTTON_ID
  );
  if (improveSearchButton) {
    improveSearchButton.addEventListener("click", () => {
      // eslint-disable-next-line no-console
      console.info("Melhorar Busca: disponivel a partir da Sprint 2.");
    });
  }
}

document.addEventListener("DOMContentLoaded", initReviewPanel);
