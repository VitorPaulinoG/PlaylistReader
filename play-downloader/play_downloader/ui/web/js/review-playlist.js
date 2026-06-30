/**
 * review-playlist.js
 *
 * Modulo da aba "Revisar Playlist" — bridge entre o formulario de selecao
 * de YAML/diretorio + tabela de resultado e `pywebview.api` (ReviewPlaylistApi).
 *
 * Eventos Python → JS (via evaluate_js):
 *   - playDownloader:reviewStarted  → { playlistName, totalTracks }
 *   - playDownloader:reviewFinished → { playlistName, totalTracks, missingCount, foundCount, missingTracks }
 *   - playDownloader:reviewError    → { message }
 */

const REVIEW_YAML_PATH_INPUT_ID = 'review-yaml-path-input';
const REVIEW_OUTPUT_DIR_INPUT_ID = 'review-output-dir-input';
const REVIEW_CHOOSE_YAML_BUTTON_ID = 'review-choose-yaml-button';
const REVIEW_CHOOSE_OUTPUT_DIR_BUTTON_ID = 'review-choose-output-dir-button';
const REVIEW_START_BUTTON_ID = 'review-start-button';
const REVIEW_PANEL_B_ERROR_ID = 'review-panel-b-error';
const REVIEW_RESULT_PANEL_ID = 'review-result-panel';
const REVIEW_RESULT_LOADING_ID = 'review-result-loading';
const REVIEW_RESULT_EMPTY_ID = 'review-result-empty';
const REVIEW_RESULT_TABLE_ID = 'review-result-table';
const REVIEW_RESULT_TBODY_ID = 'review-result-tbody';

/** Ids dos campos desabilitados durante a execucao da revisao. */
const REVIEW_FORM_FIELD_IDS = Object.freeze([
  REVIEW_CHOOSE_YAML_BUTTON_ID,
  REVIEW_CHOOSE_OUTPUT_DIR_BUTTON_ID,
  REVIEW_START_BUTTON_ID,
]);

/** Aguarda `pywebview` injetar `window.pywebview.api` antes de usa-lo. */
function getApi() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

// --- Mensagem de erro inline -------------------------------------------------

function showError(message) {
  const errorElement = document.getElementById(REVIEW_PANEL_B_ERROR_ID);
  if (!errorElement) {
    return;
  }
  errorElement.textContent = message;
  errorElement.classList.remove('is-hidden');
}

function hideError() {
  const errorElement = document.getElementById(REVIEW_PANEL_B_ERROR_ID);
  if (!errorElement) {
    return;
  }
  errorElement.textContent = '';
  errorElement.classList.add('is-hidden');
}

// --- Estado do botao "Revisar" -----------------------------------------------

/**
 * Habilita #review-start-button se e somente se AMBOS os campos de caminho
 * (YAML e diretorio) estao preenchidos. Chamada apos cada selecao bem-sucedida
 * e apos retornar do running state.
 */
function syncStartButtonState() {
  const yamlInput = document.getElementById(REVIEW_YAML_PATH_INPUT_ID);
  const outputDirInput = document.getElementById(REVIEW_OUTPUT_DIR_INPUT_ID);
  const startButton = document.getElementById(REVIEW_START_BUTTON_ID);

  if (!startButton) {
    return;
  }

  const bothFilled = Boolean(yamlInput?.value) && Boolean(outputDirInput?.value);
  startButton.disabled = !bothFilled;
}

// --- Estado de execucao (running/idle) ----------------------------------------

/**
 * Habilita/desabilita os botoes de acao durante a execucao da revisao.
 *
 * @param {boolean} isRunning - true para estado em execucao, false para idle.
 */
function setReviewRunningState(isRunning) {
  REVIEW_FORM_FIELD_IDS.forEach((elementId) => {
    const element = document.getElementById(elementId);
    if (element) {
      element.disabled = isRunning;
    }
  });
}

// --- Painel de resultado: estados (hidden/loading/empty/table) ----------------

/**
 * Controla a visibilidade dos elementos do painel de resultado.
 *
 * @param {'hidden' | 'loading' | 'empty' | 'table'} state
 */
function setResultPanelState(state) {
  const resultPanel = document.getElementById(REVIEW_RESULT_PANEL_ID);
  const loadingEl = document.getElementById(REVIEW_RESULT_LOADING_ID);
  const emptyEl = document.getElementById(REVIEW_RESULT_EMPTY_ID);
  const tableEl = document.getElementById(REVIEW_RESULT_TABLE_ID);

  if (state === 'hidden') {
    resultPanel?.classList.add('is-hidden');
    return;
  }

  resultPanel?.classList.remove('is-hidden');

  if (loadingEl) {
    loadingEl.classList.toggle('is-hidden', state !== 'loading');
  }
  if (emptyEl) {
    emptyEl.classList.toggle('is-hidden', state !== 'empty');
  }
  if (tableEl) {
    tableEl.classList.toggle('is-hidden', state !== 'table');
  }
}

// --- Renderizacao de faixas faltantes ----------------------------------------

/**
 * Popula #review-result-tbody com uma linha por faixa faltante.
 * Limpa o tbody via replaceChildren() antes de inserir as novas linhas.
 *
 * @param {Array<{title?: string, artists?: string[] | string, position?: number | null}>} missingTracks
 */
function renderMissingTracks(missingTracks) {
  const tbody = document.getElementById(REVIEW_RESULT_TBODY_ID);
  if (!tbody) {
    return;
  }

  tbody.replaceChildren();

  missingTracks.forEach((track) => {
    const row = document.createElement('tr');

    const positionCell = document.createElement('td');
    positionCell.textContent = track.position ?? '';

    const titleCell = document.createElement('td');
    titleCell.textContent = track.title ?? '';

    const artistsCell = document.createElement('td');
    artistsCell.textContent = Array.isArray(track.artists)
      ? track.artists.join(', ')
      : (track.artists ?? '');

    row.append(positionCell, titleCell, artistsCell);
    tbody.appendChild(row);
  });
}

// --- Event handlers (eventos Python → JS) ------------------------------------

function onReviewStarted(_event) {
  hideError();
  setReviewRunningState(true);
  setResultPanelState('loading');
}

function onReviewFinished(event) {
  const missingTracks = event.detail?.missingTracks ?? [];
  setReviewRunningState(false);
  syncStartButtonState();

  if (missingTracks.length === 0) {
    setResultPanelState('empty');
  } else {
    renderMissingTracks(missingTracks);
    setResultPanelState('table');
  }
}

function onReviewError(event) {
  const message = event.detail?.message ?? 'Erro desconhecido.';
  setReviewRunningState(false);
  syncStartButtonState();
  showError(message);
  setResultPanelState('hidden');
}

// --- Inicializacao -----------------------------------------------------------

/**
 * Registra os listeners de eventos DOM e eventos Python→JS.
 * Chamada automaticamente em DOMContentLoaded.
 */
function initReviewPlaylist() {
  const yamlInput = document.getElementById(REVIEW_YAML_PATH_INPUT_ID);
  const outputDirInput = document.getElementById(REVIEW_OUTPUT_DIR_INPUT_ID);
  const chooseYamlButton = document.getElementById(REVIEW_CHOOSE_YAML_BUTTON_ID);
  const chooseOutputDirButton = document.getElementById(REVIEW_CHOOSE_OUTPUT_DIR_BUTTON_ID);
  const startButton = document.getElementById(REVIEW_START_BUTTON_ID);

  if (chooseYamlButton) {
    chooseYamlButton.addEventListener('click', async () => {
      const api = getApi();
      if (!api) {
        return;
      }

      const path = await api.choose_yaml_file();
      if (!path) {
        return;
      }

      if (yamlInput) {
        yamlInput.value = path;
      }
      syncStartButtonState();
    });
  }

  if (chooseOutputDirButton) {
    chooseOutputDirButton.addEventListener('click', async () => {
      const api = getApi();
      if (!api) {
        return;
      }

      const path = await api.choose_output_dir();
      if (!path) {
        return;
      }

      if (outputDirInput) {
        outputDirInput.value = path;
      }
      syncStartButtonState();
    });
  }

  if (startButton) {
    startButton.addEventListener('click', () => {
      const api = getApi();
      if (!api) {
        return;
      }

      const yamlPath = yamlInput?.value ?? '';
      const outputDir = outputDirInput?.value ?? '';

      if (!yamlPath || !outputDir) {
        showError('Selecione o YAML e o diretório.');
        return;
      }

      hideError();
      api.review_start({ yaml_path: yamlPath, output_dir: outputDir });
    });
  }

  document.addEventListener('playDownloader:reviewStarted', onReviewStarted);
  document.addEventListener('playDownloader:reviewFinished', onReviewFinished);
  document.addEventListener('playDownloader:reviewError', onReviewError);
}

document.addEventListener('DOMContentLoaded', initReviewPlaylist);

// ---------------------------------------------------------------------------
// Exportacoes para testes unitarios
// ---------------------------------------------------------------------------
export {
  initReviewPlaylist,
  getApi,
  showError,
  hideError,
  syncStartButtonState,
  setReviewRunningState,
  setResultPanelState,
  renderMissingTracks,
  onReviewStarted,
  onReviewFinished,
  onReviewError,
};

/**
 * Remove os listeners de documento e reseta o estado do modulo.
 * Uso exclusivo em testes de unidade para garantir isolamento entre casos.
 * @internal
 */
export function _resetForTests() {
  document.removeEventListener('playDownloader:reviewStarted', onReviewStarted);
  document.removeEventListener('playDownloader:reviewFinished', onReviewFinished);
  document.removeEventListener('playDownloader:reviewError', onReviewError);
}
