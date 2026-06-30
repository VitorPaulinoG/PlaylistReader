/**
 * manual-summary-panel.js
 *
 * Modulo independente (DA-12: JS puro, sem framework) responsavel pelo
 * painel E (resumo de contadores) da aba Download Manual.
 *
 * Escuta `playDownloader:collectionFinished` (DA-14), despachado por
 * `WebviewDownloadReporter.on_collection_finished` com o payload de
 * `SummaryViewModel.from_summary` (label/total_tracks/downloaded_count/
 * skipped_count/unresolved_count/failed_count). Ao receber o evento:
 *   1. atualiza os 4 contadores do painel E manual
 *      (#manual-summary-downloaded-count, #manual-summary-skipped-count,
 *      #manual-summary-unresolved-count, #manual-summary-failed-count);
 *   2. encerra o estado "Em execucao" do painel D manual — reabilita os
 *      campos de configuracao e desabilita novamente o botao Abortar,
 *      delegando para `window.playDownloaderManualDownload.setFormRunningState`
 *      (exposto por `manual-download.js`).
 *
 * NOTA DE DESIGN (Sprint 2): os eventos playDownloader:* sao globais
 * (document-level). Quando um download manual esta em andamento, os listeners
 * deste modulo E de `summary-panel.js` (aba automatizada) AMBOS recebem o
 * evento `collectionFinished`. O modulo `summary-panel.js` ira atualizar os
 * contadores da aba automatizada e chamar `setFormRunningState(false)` da aba
 * automatizada — efeito cosmetico aceito para Sprint 2, pois nao ha impacto
 * funcional quando apenas um download corre por vez. Se necessario isolar no
 * futuro, adicionar campo `source` ao payload e filtrar por source em cada
 * listener.
 *
 * DEPENDENCIA DE RUNTIME: `window.playDownloaderManualDownload` deve estar
 * disponivel quando o evento chegar. Como `manual-download.js` e carregado
 * antes deste modulo no `index.html` (task-009) e ambos registram listeners
 * em DOMContentLoaded, a ordem de registro e garantida.
 *
 * Este modulo nunca chama `pywebview.api` - e somente receptor de eventos.
 */

const SUMMARY_ELEMENT_IDS = Object.freeze({
  downloaded_count: "manual-summary-downloaded-count",
  skipped_count: "manual-summary-skipped-count",
  unresolved_count: "manual-summary-unresolved-count",
  failed_count: "manual-summary-failed-count",
});

/** Atualiza o texto de cada contador do painel E manual a partir do payload recebido. */
function updateSummaryCounters(payload) {
  Object.entries(SUMMARY_ELEMENT_IDS).forEach(([payloadKey, elementId]) => {
    const element = document.getElementById(elementId);
    if (element) {
      element.textContent = String(payload[payloadKey] ?? 0);
    }
  });
}

/**
 * Encerra o estado "Em execucao" do painel D manual ao final da coleta.
 *
 * Delega para `window.playDownloaderManualDownload.setFormRunningState`
 * (exposto por `manual-download.js`) quando disponivel, para reaproveitar
 * a mesma logica de habilitar/desabilitar campos usada ao iniciar a execucao
 * - sem duplicar a lista de campos de configuracao em dois modulos. Caso o
 * modulo de bridge ainda nao tenha sido carregado (ordem de <script>
 * inesperada), aplica um fallback minimo direto no botao Abortar.
 */
function endRunningState() {
  if (window.playDownloaderManualDownload?.setFormRunningState) {
    window.playDownloaderManualDownload.setFormRunningState(false);
    return;
  }

  // fallback: desabilitar botao Abortar diretamente
  const abortBtn = document.getElementById("manual-abort-download-button");
  if (abortBtn) {
    abortBtn.disabled = true;
  }
}

function initManualSummaryPanel() {
  document.addEventListener("playDownloader:collectionFinished", (event) => {
    updateSummaryCounters(event.detail);
    endRunningState();
  });
}

document.addEventListener("DOMContentLoaded", initManualSummaryPanel);
