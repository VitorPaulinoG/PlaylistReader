/**
 * summary-panel.js
 *
 * Modulo independente (DA-12: JS puro, sem framework) responsavel pelo
 * painel E (resumo de contadores) da aba Download Automatizado.
 *
 * Escuta `playDownloader:collectionFinished` (DA-14), despachado por
 * `WebviewDownloadReporter.on_collection_finished` com o payload de
 * `SummaryViewModel.from_summary` (label/total_tracks/downloaded_count/
 * skipped_count/unresolved_count/failed_count). Ao receber o evento:
 *   1. atualiza os 4 contadores do painel E (#summary-downloaded-count,
 *      #summary-skipped-count, #summary-unresolved-count,
 *      #summary-failed-count);
 *   2. encerra o estado "Em execucao" do painel D - reabilita os campos de
 *      configuracao e desabilita novamente o botao Abortar (espelhando a
 *      funcao `setFormRunningState` exposta por `automated-download.js`).
 *
 * Este modulo nunca chama `pywebview.api` - e somente receptor de eventos.
 */

const SUMMARY_ELEMENT_IDS = Object.freeze({
  downloaded_count: "summary-downloaded-count",
  skipped_count: "summary-skipped-count",
  unresolved_count: "summary-unresolved-count",
  failed_count: "summary-failed-count",
});

/** Atualiza o texto de cada contador do painel E a partir do payload recebido. */
function updateSummaryCounters(payload) {
  Object.entries(SUMMARY_ELEMENT_IDS).forEach(([payloadKey, elementId]) => {
    const element = document.getElementById(elementId);
    if (element) {
      element.textContent = String(payload[payloadKey] ?? 0);
    }
  });
}

/**
 * Encerra o estado "Em execucao" do painel D ao final da coleta.
 *
 * Delega para `window.playDownloaderAutomatedDownload.setFormRunningState`
 * (exposto por `automated-download.js`) quando disponivel, para reaproveitar
 * a mesma logica de habilitar/desabilitar usada ao iniciar a execucao - sem
 * duplicar a lista de campos de configuracao em dois modulos. Caso o modulo
 * de bridge ainda nao tenha sido carregado (ordem de <script> inesperada),
 * aplica um fallback minimo direto no botao Abortar.
 */
function endRunningState() {
  const bridge = window.playDownloaderAutomatedDownload;
  if (bridge && typeof bridge.setFormRunningState === "function") {
    bridge.setFormRunningState(false);
    return;
  }

  const abortButton = document.getElementById("abort-download-button");
  if (abortButton) {
    abortButton.disabled = true;
  }
}

function initSummaryPanel() {
  document.addEventListener("playDownloader:collectionFinished", (event) => {
    updateSummaryCounters(event.detail);
    endRunningState();
  });
}

document.addEventListener("DOMContentLoaded", initSummaryPanel);
