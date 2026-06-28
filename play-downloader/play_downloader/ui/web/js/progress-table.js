/**
 * progress-table.js
 *
 * Modulo independente (DA-12: JS puro, sem framework) responsavel pela
 * tabela de progresso do painel D (`#progress-table` / `#progress-table-tbody`
 * em `index.html`, task-018).
 *
 * Escuta os eventos `CustomEvent` despachados por `WebviewDownloadReporter`
 * via `window.evaluate_js` (DA-14, transporte Python -> JS):
 *   - `playDownloader:trackStarted`     -> cria uma nova <tr> para o index
 *   - `playDownloader:trackSkipped`     -> atualiza a <tr> existente (pelo index)
 *   - `playDownloader:trackDownloaded`  -> idem
 *   - `playDownloader:trackFailed`      -> idem
 *   - `playDownloader:trackUnresolved`  -> idem
 *
 * Cada payload de "trackStarted" segue o formato de `TrackViewModel.from_track`
 * (title/artists/album/position/index/total_tracks); os demais eventos
 * seguem `TrackViewModel.from_result` (mesmos campos + status/output_path/
 * error). Nenhuma chamada a `pywebview.api` ocorre neste modulo - e somente
 * receptor de eventos, nunca emissor.
 */

const PROGRESS_TABLE_TBODY_ID = "progress-table-tbody";

/** Rotulos de status exibidos na coluna "Status" da tabela de progresso. */
const STATUS_LABELS = Object.freeze({
  started: "Em andamento",
  downloaded: "Baixada",
  skipped: "Pulada",
  unresolved: "Nao resolvida",
  failed: "Falha",
});

/**
 * Formata a coluna "Faixa" a partir de title/artists, replicando
 * `Track.display_title` (titulo + primeiro artista, quando existir).
 */
function formatTrackLabel(payload) {
  const artists = Array.isArray(payload.artists) ? payload.artists : [];
  if (artists.length === 0) {
    return payload.title;
  }
  return `${payload.title} - ${artists[0]}`;
}

/**
 * Formata a coluna "Arquivo de saida / Erro" a partir do payload de
 * conclusao (`output_path`/`error`, ambos podem ser `null`).
 */
function formatOutcome(payload) {
  if (payload.error) {
    return payload.error;
  }
  if (payload.output_path) {
    return payload.output_path;
  }
  return "";
}

/** Localiza (ou retorna `null`) a <tr> existente para um determinado index. */
function findRow(tbody, index) {
  return tbody.querySelector(`tr[data-track-index="${index}"]`);
}

/** Cria e anexa uma nova <tr> ao tbody para a faixa recem-iniciada. */
function appendStartedRow(tbody, payload) {
  const row = document.createElement("tr");
  row.dataset.trackIndex = String(payload.index);

  const statusCell = document.createElement("td");
  statusCell.className = "progress-table__status";
  statusCell.textContent = STATUS_LABELS.started;

  const trackCell = document.createElement("td");
  trackCell.className = "progress-table__track";
  trackCell.textContent = formatTrackLabel(payload);

  const outcomeCell = document.createElement("td");
  outcomeCell.className = "progress-table__outcome";
  outcomeCell.textContent = "";

  row.append(statusCell, trackCell, outcomeCell);
  tbody.appendChild(row);
}

/** Atualiza a <tr> existente do index com o resultado final da faixa. */
function updateRowOutcome(row, statusKey, payload) {
  const statusCell = row.querySelector(".progress-table__status");
  const trackCell = row.querySelector(".progress-table__track");
  const outcomeCell = row.querySelector(".progress-table__outcome");

  if (statusCell) {
    statusCell.textContent = STATUS_LABELS[statusKey] ?? statusKey;
  }
  if (trackCell) {
    trackCell.textContent = formatTrackLabel(payload);
  }
  if (outcomeCell) {
    outcomeCell.textContent = formatOutcome(payload);
  }
}

/**
 * Handler comum aos 4 eventos de conclusao de faixa (trackSkipped/
 * trackDownloaded/trackFailed/trackUnresolved) - atualiza a MESMA linha
 * criada por `trackStarted`, nunca cria uma segunda linha duplicada para o
 * mesmo index. Caso a linha ainda nao exista (ex: pagina recarregada no
 * meio de uma execucao), cria uma nova como fallback defensivo.
 */
function handleTrackOutcome(statusKey, tbody, event) {
  const payload = event.detail;
  const row = findRow(tbody, payload.index);
  if (row) {
    updateRowOutcome(row, statusKey, payload);
    return;
  }

  appendStartedRow(tbody, payload);
  const createdRow = findRow(tbody, payload.index);
  if (createdRow) {
    updateRowOutcome(createdRow, statusKey, payload);
  }
}

/**
 * Esvazia a tabela de progresso - chamado no inicio de uma nova execucao
 * (`playDownloader:collectionStarted`) para que uma execucao anterior nao
 * deixe linhas obsoletas visiveis na proxima.
 */
function clearProgressTable(tbody) {
  tbody.replaceChildren();
}

/** Registra todos os listeners deste modulo em `document`. */
function initProgressTable() {
  const tbody = document.getElementById(PROGRESS_TABLE_TBODY_ID);
  if (!tbody) {
    return;
  }

  document.addEventListener("playDownloader:collectionStarted", () => {
    clearProgressTable(tbody);
  });

  document.addEventListener("playDownloader:trackStarted", (event) => {
    const payload = event.detail;
    if (!findRow(tbody, payload.index)) {
      appendStartedRow(tbody, payload);
    }
  });

  document.addEventListener("playDownloader:trackSkipped", (event) =>
    handleTrackOutcome("skipped", tbody, event)
  );
  document.addEventListener("playDownloader:trackDownloaded", (event) =>
    handleTrackOutcome("downloaded", tbody, event)
  );
  document.addEventListener("playDownloader:trackFailed", (event) =>
    handleTrackOutcome("failed", tbody, event)
  );
  document.addEventListener("playDownloader:trackUnresolved", (event) =>
    handleTrackOutcome("unresolved", tbody, event)
  );
}

document.addEventListener("DOMContentLoaded", initProgressTable);
