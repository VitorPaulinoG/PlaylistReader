/**
 * automated-download.js
 *
 * Modulo principal (DA-12: JS puro, sem framework/bundler) da aba Download
 * Automatizado - faz a bridge entre os paineis B/C/D (`index.html`,
 * task-018) e `pywebview.api` (`AutomatedDownloadApi`, task-024):
 *
 *   - Painel B: liga "Selecionar YAML"/"Selecionar diretorio" a
 *     `pywebview.api.choose_yaml_file()`/`choose_output_dir()`; ao
 *     preencher o YAML, dispara `pywebview.api.load_playlist(...)`
 *     automaticamente para popular o painel C.
 *   - Painel C: alterna entre os 3 estados (loading/empty/tabela) conforme
 *     o retorno de `load_playlist`, ou exibe o erro inline do painel B.
 *   - Painel D: dependencias Busca Heuristica -> Com Revisao (AC-06) e
 *     Paginacao -> Tamanho/Deslocamento; dispara `start_download`/`abort`.
 *
 * Transporte de eventos Python -> JS (DA-14): a tabela de progresso e o
 * resumo de contadores sao responsabilidade exclusiva de
 * `progress-table.js`/`summary-panel.js` (cada um escuta seus proprios
 * eventos `playDownloader:*`) - este modulo nao escuta nenhum desses
 * eventos diretamente. Em vez disso, expoe `setFormRunningState` em
 * `window.playDownloaderAutomatedDownload` para que `summary-panel.js`
 * (ao receber `playDownloader:collectionFinished`) reutilize a mesma logica
 * de habilitar/desabilitar os campos do painel D usada ao iniciar a
 * execucao, sem duplicar a lista de campos em dois modulos.
 */

const PANEL_B_ERROR_ID = "panel-b-error";
const YAML_PATH_INPUT_ID = "yaml-path-input";
const OUTPUT_DIR_INPUT_ID = "output-dir-input";
const CHOOSE_YAML_BUTTON_ID = "choose-yaml-button";
const CHOOSE_OUTPUT_DIR_BUTTON_ID = "choose-output-dir-button";

const PLAYLIST_NAME_INPUT_ID = "playlist-name-input";
const PANEL_C_IDLE_ID = "panel-c-idle";
const PANEL_C_LOADING_ID = "panel-c-loading";
const PANEL_C_EMPTY_ID = "panel-c-empty";
const PANEL_C_TABLE_ID = "panel-c-tracks-table";
const PANEL_C_TBODY_ID = "panel-c-tracks-tbody";

const SMART_SEARCH_SWITCH_ID = "smart-search-switch";
const REVIEW_SEARCH_CHECKBOX_ID = "review-search-checkbox";
const PAGINATION_SWITCH_ID = "pagination-switch";
const PAGE_SIZE_INPUT_ID = "page-size-input";
const PAGE_OFFSET_INPUT_ID = "page-offset-input";
const START_DOWNLOAD_BUTTON_ID = "start-download-button";
const ABORT_DOWNLOAD_BUTTON_ID = "abort-download-button";

/** Ids dos campos de configuracao do painel D desabilitados durante a execucao. */
const CONFIG_FIELD_IDS = Object.freeze([
  SMART_SEARCH_SWITCH_ID,
  REVIEW_SEARCH_CHECKBOX_ID,
  PAGINATION_SWITCH_ID,
  PAGE_SIZE_INPUT_ID,
  PAGE_OFFSET_INPUT_ID,
  START_DOWNLOAD_BUTTON_ID,
  CHOOSE_YAML_BUTTON_ID,
  CHOOSE_OUTPUT_DIR_BUTTON_ID,
]);

/** Aguarda `pywebview` injetar `window.pywebview.api` antes de usa-lo. */
function getApi() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

// --- Painel B: selecao de YAML/diretorio + estado Error -------------------

function showPanelBError(message) {
  const errorElement = document.getElementById(PANEL_B_ERROR_ID);
  if (!errorElement) {
    return;
  }
  errorElement.textContent = message;
  errorElement.classList.remove("is-hidden");
}

function hidePanelBError() {
  const errorElement = document.getElementById(PANEL_B_ERROR_ID);
  if (!errorElement) {
    return;
  }
  errorElement.textContent = "";
  errorElement.classList.add("is-hidden");
}

// --- Painel C: 3 estados (loading/empty/tabela) + estado idle -------------

function setPanelCState(state) {
  const elements = {
    idle: document.getElementById(PANEL_C_IDLE_ID),
    loading: document.getElementById(PANEL_C_LOADING_ID),
    empty: document.getElementById(PANEL_C_EMPTY_ID),
    table: document.getElementById(PANEL_C_TABLE_ID),
  };

  Object.entries(elements).forEach(([key, element]) => {
    if (!element) {
      return;
    }
    element.classList.toggle("is-hidden", key !== state);
  });
}

function renderPlaylistTracks(tracks) {
  const tbody = document.getElementById(PANEL_C_TBODY_ID);
  if (!tbody) {
    return;
  }

  tbody.replaceChildren();

  tracks.forEach((track) => {
    const row = document.createElement("tr");

    const titleCell = document.createElement("td");
    titleCell.textContent = track.title ?? "";

    const artistsCell = document.createElement("td");
    artistsCell.textContent = Array.isArray(track.artists)
      ? track.artists.join(", ")
      : "";

    const albumCell = document.createElement("td");
    albumCell.textContent = track.album ?? "";

    const positionCell = document.createElement("td");
    positionCell.textContent = track.position ?? "";

    row.append(titleCell, artistsCell, albumCell, positionCell);
    tbody.appendChild(row);
  });
}

/**
 * Carrega a playlist do YAML selecionado (painel C) sem iniciar nenhum
 * download - delega a `pywebview.api.load_playlist(yamlPath)`.
 */
async function loadPlaylist(yamlPath) {
  const api = getApi();
  if (!api) {
    return;
  }

  hidePanelBError();
  setPanelCState("loading");

  let response;
  try {
    response = await api.load_playlist(yamlPath);
  } catch (error) {
    setPanelCState("idle");
    showPanelBError(String(error));
    return;
  }

  if (response && response.error) {
    setPanelCState("idle");
    showPanelBError(response.error);
    return;
  }

  const playlistNameInput = document.getElementById(PLAYLIST_NAME_INPUT_ID);
  if (playlistNameInput) {
    playlistNameInput.value = response.name ?? "";
  }

  const tracks = Array.isArray(response.tracks) ? response.tracks : [];
  if (tracks.length === 0) {
    setPanelCState("empty");
    return;
  }

  renderPlaylistTracks(tracks);
  setPanelCState("table");
}

function initPanelB() {
  const yamlInput = document.getElementById(YAML_PATH_INPUT_ID);
  const outputDirInput = document.getElementById(OUTPUT_DIR_INPUT_ID);
  const chooseYamlButton = document.getElementById(CHOOSE_YAML_BUTTON_ID);
  const chooseOutputDirButton = document.getElementById(
    CHOOSE_OUTPUT_DIR_BUTTON_ID
  );

  if (chooseYamlButton) {
    chooseYamlButton.addEventListener("click", async () => {
      const api = getApi();
      if (!api) {
        return;
      }

      const selectedPath = await api.choose_yaml_file();
      // `None`/cancelamento do dialogo nativo nao e um erro - apenas nao
      // preenche o campo, conforme a task-025 (technicalNotes).
      if (!selectedPath) {
        return;
      }

      if (yamlInput) {
        yamlInput.value = selectedPath;
      }
      await loadPlaylist(selectedPath);
    });
  }

  if (chooseOutputDirButton) {
    chooseOutputDirButton.addEventListener("click", async () => {
      const api = getApi();
      if (!api) {
        return;
      }

      const selectedPath = await api.choose_output_dir();
      if (!selectedPath) {
        return;
      }

      if (outputDirInput) {
        outputDirInput.value = selectedPath;
      }
    });
  }
}

// --- Painel D: dependencias entre campos -----------------------------------

/** AC-06: "Com Revisao" so fica habilitado quando "Busca Heuristica" esta ligada. */
function syncReviewSearchAvailability() {
  const smartSearchSwitch = document.getElementById(SMART_SEARCH_SWITCH_ID);
  const reviewSearchCheckbox = document.getElementById(
    REVIEW_SEARCH_CHECKBOX_ID
  );
  if (!smartSearchSwitch || !reviewSearchCheckbox) {
    return;
  }

  const smartSearchEnabled = smartSearchSwitch.checked;
  reviewSearchCheckbox.disabled = !smartSearchEnabled;

  // Se Busca Heuristica for desmarcada depois de Com Revisao ja estar
  // marcada, desmarca automaticamente (alem de desabilitar) - AC-06.
  if (!smartSearchEnabled) {
    reviewSearchCheckbox.checked = false;
  }
}

/** Tamanho/Deslocamento so ficam habilitados quando "Paginacao" esta ligada. */
function syncPaginationFieldsAvailability() {
  const paginationSwitch = document.getElementById(PAGINATION_SWITCH_ID);
  const pageSizeInput = document.getElementById(PAGE_SIZE_INPUT_ID);
  const pageOffsetInput = document.getElementById(PAGE_OFFSET_INPUT_ID);
  if (!paginationSwitch || !pageSizeInput || !pageOffsetInput) {
    return;
  }

  const paginationEnabled = paginationSwitch.checked;
  pageSizeInput.disabled = !paginationEnabled;
  pageOffsetInput.disabled = !paginationEnabled;
}

function initPanelDDependencies() {
  const smartSearchSwitch = document.getElementById(SMART_SEARCH_SWITCH_ID);
  const paginationSwitch = document.getElementById(PAGINATION_SWITCH_ID);

  if (smartSearchSwitch) {
    smartSearchSwitch.addEventListener("change", syncReviewSearchAvailability);
  }
  if (paginationSwitch) {
    paginationSwitch.addEventListener(
      "change",
      syncPaginationFieldsAvailability
    );
  }

  // Estado inicial (HTML ja nasce com os atributos disabled corretos pela
  // task-018, mas reaplicar aqui garante consistencia caso o estado dos
  // switches mude por algum outro motivo antes do primeiro "change").
  syncReviewSearchAvailability();
  syncPaginationFieldsAvailability();
}

// --- Painel D: validacao rapida + estado "Em execucao" ---------------------

/** Validacao rapida de formulario (YAML e diretorio obrigatorios). */
function validateStartDownloadForm(yamlPath, outputDir) {
  if (!yamlPath) {
    return "Selecione o arquivo YAML da playlist antes de iniciar.";
  }
  if (!outputDir) {
    return "Selecione o diretorio de destino antes de iniciar.";
  }
  return null;
}

/**
 * Habilita/desabilita os campos de configuracao do painel D e o botao
 * Abortar conforme o estado "Em execucao". Exposta em
 * `window.playDownloaderAutomatedDownload` para que `summary-panel.js`
 * reutilize a mesma logica ao receber `playDownloader:collectionFinished`.
 */
function setFormRunningState(isRunning) {
  CONFIG_FIELD_IDS.forEach((elementId) => {
    const element = document.getElementById(elementId);
    if (element) {
      element.disabled = isRunning;
    }
  });

  const abortButton = document.getElementById(ABORT_DOWNLOAD_BUTTON_ID);
  if (abortButton) {
    abortButton.disabled = !isRunning;
  }
}

function buildFormData() {
  const yamlPath = document.getElementById(YAML_PATH_INPUT_ID)?.value ?? "";
  const outputDir = document.getElementById(OUTPUT_DIR_INPUT_ID)?.value ?? "";
  const smartSearch =
    document.getElementById(SMART_SEARCH_SWITCH_ID)?.checked ?? false;
  const reviewSearch =
    document.getElementById(REVIEW_SEARCH_CHECKBOX_ID)?.checked ?? false;
  const paginationEnabled =
    document.getElementById(PAGINATION_SWITCH_ID)?.checked ?? false;
  const pageSizeValue = document.getElementById(PAGE_SIZE_INPUT_ID)?.value ?? "";
  const pageOffsetValue =
    document.getElementById(PAGE_OFFSET_INPUT_ID)?.value ?? "";

  return {
    yaml_path: yamlPath,
    output_dir: outputDir,
    smart_search: smartSearch,
    review_search: reviewSearch,
    page_size: paginationEnabled && pageSizeValue !== "" ? Number(pageSizeValue) : null,
    page_offset: paginationEnabled && pageOffsetValue !== "" ? Number(pageOffsetValue) : 0,
  };
}

function initPanelDActions() {
  const startButton = document.getElementById(START_DOWNLOAD_BUTTON_ID);
  const abortButton = document.getElementById(ABORT_DOWNLOAD_BUTTON_ID);

  if (startButton) {
    startButton.addEventListener("click", () => {
      const formData = buildFormData();
      const validationError = validateStartDownloadForm(
        formData.yaml_path,
        formData.output_dir
      );
      if (validationError) {
        showPanelBError(validationError);
        return;
      }

      hidePanelBError();

      const api = getApi();
      if (!api) {
        return;
      }

      setFormRunningState(true);
      api.start_download(formData);
    });
  }

  if (abortButton) {
    abortButton.addEventListener("click", () => {
      const api = getApi();
      if (!api) {
        return;
      }
      api.abort();
    });
  }
}

function initAutomatedDownload() {
  initPanelB();
  initPanelDDependencies();
  initPanelDActions();
}

document.addEventListener("DOMContentLoaded", initAutomatedDownload);

// Exposto para reuso por outros modulos deste mesmo fluxo (summary-panel.js)
// sem duplicar a lista de campos de configuracao do painel D (DA-12).
window.playDownloaderAutomatedDownload = {
  setFormRunningState,
};
