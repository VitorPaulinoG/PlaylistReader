/**
 * overwrite-modal.js
 *
 * Modulo independente (DA-12: JS puro, sem framework/bundler) responsavel
 * pelo Modal de Overwrite (`#overwrite-modal`, `index.html`, task-019) -
 * conflito de arquivo de destino ja existente (AC-04, BR-003).
 *
 * Escuta o evento `CustomEvent` despachado por
 * `WebviewDownloadReporter.confirm_overwrite` via `window.evaluate_js`
 * (DA-14, transporte Python -> JS):
 *   - `playDownloader:overwriteConflict` -> exibe o modal e popula o texto
 *     de confirmacao a partir do payload de `OverwriteViewModel.from_track`
 *     (track_title, existing_path).
 *
 * Os 2 botoes de decisao chamam
 * `pywebview.api.submit_overwrite_decision('replace'|'replace_always'|'skip')`
 * e, na sequencia, ocultam o modal imediatamente - a UI nunca aguarda a
 * resposta do Backend antes de ocultar (fire-and-forget do ponto de vista
 * do JS, mesmo padrao de `review-panel.js`).
 *
 * "Substituir" consulta o estado do checkbox "Sempre substituir nesta
 * execucao" (`#overwrite-always-checkbox`) no momento do clique para
 * decidir entre 'replace' e 'replace_always'. "Nao substituir" sempre envia
 * 'skip', independentemente do estado do checkbox (a opcao "sempre" so se
 * aplica ao fluxo de substituicao, agents/spec.md Secao 9).
 *
 * Este modulo NAO replica nenhuma logica de "nao perguntar novamente nesta
 * execucao" - essa responsabilidade e inteiramente do Backend
 * (`AutomatedDownloadUseCase`, flag local `always_replace`, DA-09). O JS so
 * reage a cada `playDownloader:overwriteConflict` que de fato chegar; se o
 * Backend nao perguntar de novo, o evento simplesmente nao e disparado.
 */

const OVERWRITE_MODAL_ID = "overwrite-modal";
const OVERWRITE_MODAL_MESSAGE_ID = "overwrite-modal-message";
const OVERWRITE_ALWAYS_CHECKBOX_ID = "overwrite-always-checkbox";
const OVERWRITE_REPLACE_BUTTON_ID = "overwrite-replace-button";
const OVERWRITE_SKIP_BUTTON_ID = "overwrite-skip-button";

/** Aguarda `pywebview` injetar `window.pywebview.api` antes de usa-lo. */
function getApi() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

/**
 * Exibe o modal de Overwrite (remove ".is-hidden") e garante que o
 * checkbox "Sempre substituir nesta execucao" comeca desmarcado - nunca
 * mantem o estado marcado de uma execucao/conflito anterior.
 */
function showOverwriteModal() {
  const modal = document.getElementById(OVERWRITE_MODAL_ID);
  if (modal) {
    modal.classList.remove("is-hidden");
  }

  const alwaysCheckbox = document.getElementById(OVERWRITE_ALWAYS_CHECKBOX_ID);
  if (alwaysCheckbox) {
    alwaysCheckbox.checked = false;
  }
}

/** Oculta o modal de Overwrite (adiciona ".is-hidden"). */
function hideOverwriteModal() {
  const modal = document.getElementById(OVERWRITE_MODAL_ID);
  if (modal) {
    modal.classList.add("is-hidden");
  }
}

/**
 * Popula o texto de confirmacao a partir do payload de
 * `OverwriteViewModel.from_track` (track_title, existing_path).
 */
function renderOverwriteConflict(payload) {
  const messageElement = document.getElementById(OVERWRITE_MODAL_MESSAGE_ID);
  if (!messageElement) {
    return;
  }

  const trackTitle = payload.track_title ?? "";
  const existingPath = payload.existing_path ?? "";
  messageElement.textContent = `O arquivo de "${trackTitle}" ja existe em "${existingPath}". Deseja substituir?`;
}

/**
 * Envia a decisao do usuario via
 * `pywebview.api.submit_overwrite_decision(...)` e oculta o modal
 * imediatamente - nunca aguarda a resposta do Backend antes de ocultar.
 */
function submitOverwriteDecision(decision) {
  const api = getApi();
  if (api) {
    api.submit_overwrite_decision(decision);
  }
  hideOverwriteModal();
}

function initOverwriteModal() {
  document.addEventListener("playDownloader:overwriteConflict", (event) => {
    const payload = event.detail;
    renderOverwriteConflict(payload);
    showOverwriteModal();
  });

  const replaceButton = document.getElementById(OVERWRITE_REPLACE_BUTTON_ID);
  if (replaceButton) {
    replaceButton.addEventListener("click", () => {
      const alwaysCheckbox = document.getElementById(OVERWRITE_ALWAYS_CHECKBOX_ID);
      const alwaysChecked = Boolean(alwaysCheckbox && alwaysCheckbox.checked);
      submitOverwriteDecision(alwaysChecked ? "replace_always" : "replace");
    });
  }

  const skipButton = document.getElementById(OVERWRITE_SKIP_BUTTON_ID);
  if (skipButton) {
    skipButton.addEventListener("click", () => submitOverwriteDecision("skip"));
  }
}

document.addEventListener("DOMContentLoaded", initOverwriteModal);
