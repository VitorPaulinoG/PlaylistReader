/**
 * manual-download.js
 *
 * Modulo principal da aba Download Manual — faz a bridge entre o formulario
 * de dados da musica (#manual-panel-b), a configuracao (#manual-panel-d) e
 * `pywebview.api` (AppApi.manual_start_download / manual_abort).
 *
 * Responsabilidades:
 *   - Gerenciar chips de artistas (adicionar, remover, renderizar).
 *   - Sincronizar dependencias entre campos: URL direta desativa Busca
 *     Heuristica (BR-021); Com Revisao depende de Busca Heuristica (BR-002).
 *   - Validar o formulario antes de iniciar o download.
 *   - Gerenciar o estado idle/running (habilitar/desabilitar campos).
 *   - Integrar o contexto "Melhorar Busca": preencher o formulario a partir
 *     do evento improveSearchRequested e notificar o backend ao concluir.
 *
 * Expoe `window.playDownloaderManualDownload.setFormRunningState` para que
 * `manual-summary-panel.js` reutilize a mesma logica ao encerrar a execucao.
 */

const MANUAL_TITLE_INPUT_ID = 'manual-title-input';
const MANUAL_ARTISTS_INPUT_ID = 'manual-artists-input';
const MANUAL_ARTISTS_ADD_BTN_ID = 'manual-artists-add-button';
const MANUAL_ARTISTS_CHIPS_ID = 'manual-artists-chips';
const MANUAL_ALBUM_INPUT_ID = 'manual-album-input';
const MANUAL_POSITION_INPUT_ID = 'manual-position-input';
const MANUAL_URL_INPUT_ID = 'manual-url-input';
const MANUAL_OUTPUT_DIR_INPUT_ID = 'manual-output-dir-input';
const MANUAL_CHOOSE_OUTPUT_DIR_BTN_ID = 'manual-choose-output-dir-button';
const MANUAL_PANEL_B_ERROR_ID = 'manual-panel-b-error';
const MANUAL_SMART_SEARCH_SWITCH_ID = 'manual-smart-search-switch';
const MANUAL_REVIEW_SEARCH_CHECKBOX_ID = 'manual-review-search-checkbox';
const MANUAL_START_BTN_ID = 'manual-start-download-button';
const MANUAL_ABORT_BTN_ID = 'manual-abort-download-button';

/** Ids dos campos de configuracao desabilitados durante a execucao. */
const CONFIG_FIELD_IDS = Object.freeze([
  MANUAL_SMART_SEARCH_SWITCH_ID,
  MANUAL_REVIEW_SEARCH_CHECKBOX_ID,
  MANUAL_TITLE_INPUT_ID,
  MANUAL_ALBUM_INPUT_ID,
  MANUAL_POSITION_INPUT_ID,
  MANUAL_URL_INPUT_ID,
  MANUAL_OUTPUT_DIR_INPUT_ID,
  MANUAL_CHOOSE_OUTPUT_DIR_BTN_ID,
  MANUAL_ARTISTS_INPUT_ID,
  MANUAL_ARTISTS_ADD_BTN_ID,
  MANUAL_START_BTN_ID,
]);

/** Lista ordenada de artistas adicionados pelo usuario. */
let _artists = [];

/**
 * Verdadeiro quando este formulario foi preenchido a partir de um evento
 * "Melhorar Busca" e aguarda a conclusao do download manual para notificar
 * o backend (AppApi.notify_manual_download_complete).
 */
let _isImproveSearchContext = false;

/** Aguarda `pywebview` injetar `window.pywebview.api` antes de usa-lo. */
function getApi() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

// --- Chips de artistas -------------------------------------------------------

/**
 * Recria todos os chips no container #manual-artists-chips com base em
 * `_artists`. Cada chip contem um <span> com o nome e um <button> de remocao.
 */
function renderArtists() {
  const chipsContainer = document.getElementById(MANUAL_ARTISTS_CHIPS_ID);
  if (!chipsContainer) {
    return;
  }

  chipsContainer.replaceChildren();

  _artists.forEach((artist, i) => {
    const chip = document.createElement('span');
    chip.className = 'artist-chip';

    const text = document.createElement('span');
    text.className = 'artist-chip__text';
    text.textContent = artist;

    const removeBtn = document.createElement('button');
    removeBtn.type = 'button';
    removeBtn.className = 'artist-chip__remove';
    removeBtn.setAttribute('aria-label', 'Remover artista');
    removeBtn.textContent = '×';
    removeBtn.addEventListener('click', () => removeArtist(i));

    chip.append(text, removeBtn);
    chipsContainer.appendChild(chip);
  });
}

/**
 * Adiciona um artista a lista. Ignora valor vazio ou duplicata case-sensitive.
 * Limpa o input de artistas apos adicionar.
 */
function addArtist(name) {
  const trimmed = (name ?? '').trim();
  if (!trimmed) {
    return;
  }
  if (_artists.includes(trimmed)) {
    return;
  }
  _artists.push(trimmed);
  renderArtists();

  const artistInput = document.getElementById(MANUAL_ARTISTS_INPUT_ID);
  if (artistInput) {
    artistInput.value = '';
  }
}

/** Remove o artista no indice fornecido e re-renderiza os chips. */
function removeArtist(index) {
  _artists.splice(index, 1);
  renderArtists();
}

/** Retorna uma copia rasa da lista de artistas atual. */
function getArtists() {
  return _artists.slice();
}

// --- Dependencias entre campos (BR-021, BR-002) ------------------------------

/**
 * BR-002: "Com Revisao" so fica habilitado quando "Busca Heuristica" esta
 * marcada e nao desabilitada. Se smart-search for desmarcado/desabilitado,
 * desmarca e desabilita review-search automaticamente.
 */
function syncReviewSearchAvailability() {
  const smartSearchSwitch = document.getElementById(MANUAL_SMART_SEARCH_SWITCH_ID);
  const reviewSearchCheckbox = document.getElementById(MANUAL_REVIEW_SEARCH_CHECKBOX_ID);
  if (!smartSearchSwitch || !reviewSearchCheckbox) {
    return;
  }

  const smartActive = smartSearchSwitch.checked && !smartSearchSwitch.disabled;
  reviewSearchCheckbox.disabled = !smartActive;

  if (!smartActive) {
    reviewSearchCheckbox.checked = false;
  }
}

/**
 * BR-021: quando o campo "URL direta" esta preenchido, "Busca Heuristica"
 * fica desabilitada e desmarcada — URL direta implica download imediato sem
 * busca. Quando URL e limpa, re-habilita o switch.
 * Chama syncReviewSearchAvailability() para propagar o efeito em cascata.
 */
function syncSmartSearchFromUrl() {
  const urlInput = document.getElementById(MANUAL_URL_INPUT_ID);
  const smartSearchSwitch = document.getElementById(MANUAL_SMART_SEARCH_SWITCH_ID);
  if (!urlInput || !smartSearchSwitch) {
    return;
  }

  const hasUrl = urlInput.value.trim().length > 0;
  smartSearchSwitch.disabled = hasUrl;
  if (hasUrl) {
    smartSearchSwitch.checked = false;
  }

  syncReviewSearchAvailability();
}

// --- Painel B: mensagem de erro inline --------------------------------------

function showPanelBError(message) {
  const errorElement = document.getElementById(MANUAL_PANEL_B_ERROR_ID);
  if (!errorElement) {
    return;
  }
  errorElement.textContent = message;
  errorElement.classList.remove('is-hidden');
}

function hidePanelBError() {
  const errorElement = document.getElementById(MANUAL_PANEL_B_ERROR_ID);
  if (!errorElement) {
    return;
  }
  errorElement.textContent = '';
  errorElement.classList.add('is-hidden');
}

// --- Formulario: construcao e validacao -------------------------------------

/**
 * Constroi o objeto de dados do formulario para envio ao backend.
 * Campos opcionais vazios sao normalizados para null.
 */
function buildFormData() {
  const titleInput = document.getElementById(MANUAL_TITLE_INPUT_ID);
  const albumInput = document.getElementById(MANUAL_ALBUM_INPUT_ID);
  const positionInput = document.getElementById(MANUAL_POSITION_INPUT_ID);
  const urlInput = document.getElementById(MANUAL_URL_INPUT_ID);
  const outputDirInput = document.getElementById(MANUAL_OUTPUT_DIR_INPUT_ID);
  const smartSearchSwitch = document.getElementById(MANUAL_SMART_SEARCH_SWITCH_ID);
  const reviewSearchCheckbox = document.getElementById(MANUAL_REVIEW_SEARCH_CHECKBOX_ID);

  return {
    title: titleInput ? titleInput.value.trim() : '',
    artists: getArtists(),
    album: albumInput ? (albumInput.value.trim() || null) : null,
    position: (positionInput && positionInput.value) ? Number(positionInput.value) : null,
    source_url: urlInput ? (urlInput.value.trim() || null) : null,
    output_dir: outputDirInput ? outputDirInput.value.trim() : '',
    smart_search: !!(smartSearchSwitch && smartSearchSwitch.checked && !smartSearchSwitch.disabled),
    review_search: !!(reviewSearchCheckbox && reviewSearchCheckbox.checked && !reviewSearchCheckbox.disabled),
  };
}

/**
 * Validacao rapida dos campos obrigatorios antes de iniciar o download.
 * Retorna uma string de erro descritiva ou null se o formulario e valido.
 */
function validateForm(formData) {
  if (!formData.title) {
    return 'Título é obrigatório.';
  }
  if (formData.artists.length === 0) {
    return 'Adicione pelo menos um artista.';
  }
  if (!formData.output_dir) {
    return 'Selecione um diretório de destino.';
  }
  return null;
}

// --- Estado idle/running ----------------------------------------------------

/**
 * Habilita/desabilita os campos de configuracao e o botao Abortar conforme
 * o estado "Em execucao". Exposta em `window.playDownloaderManualDownload`
 * para que `manual-summary-panel.js` reutilize a mesma logica ao encerrar a
 * execucao sem duplicar a lista de campos CONFIG_FIELD_IDS.
 *
 * @param {boolean} isRunning - true para estado em execucao, false para idle.
 */
function setFormRunningState(isRunning) {
  CONFIG_FIELD_IDS.forEach((elementId) => {
    const element = document.getElementById(elementId);
    if (element) {
      element.disabled = isRunning;
    }
  });

  const abortButton = document.getElementById(MANUAL_ABORT_BTN_ID);
  if (abortButton) {
    abortButton.disabled = !isRunning;
  }

  const chipsContainer = document.getElementById(MANUAL_ARTISTS_CHIPS_ID);
  if (chipsContainer) {
    chipsContainer.classList.toggle('artists-chips-field--disabled', isRunning);
  }
}

// --- Contexto "Melhorar Busca" -----------------------------------------------

/**
 * Preenche o formulario a partir do payload de improveSearchRequested.
 * Limpa os artistas atuais antes de adicionar os novos para evitar acumulacao
 * em chamadas repetidas. Desabilita Busca Heuristica (o contexto de Melhorar
 * Busca nao usa heuristica — a thread original aguarda; a busca foi a causa
 * do acionamento desta acao).
 *
 * @param {{ title?: string, artists?: string[] }} payload
 */
function fillImproveSearchForm(payload) {
  _artists = [];

  const titleInput = document.getElementById(MANUAL_TITLE_INPUT_ID);
  if (titleInput) {
    titleInput.value = payload.title ?? '';
  }

  (payload.artists || []).forEach((a) => addArtist(a));

  const smartSwitch = document.getElementById(MANUAL_SMART_SEARCH_SWITCH_ID);
  if (smartSwitch) {
    smartSwitch.checked = false;
    smartSwitch.disabled = true;
  }

  syncReviewSearchAvailability();

  _isImproveSearchContext = true;
}

// --- Handlers nomeados para eventos de documento ----------------------------
// Funcoes nomeadas (nao anonimas) permitem remocao precisa via removeEventListener
// em testes (teardown) e em eventuais chamadas de cleanup futuras.

function _handleImproveSearchRequested(e) {
  fillImproveSearchForm(e.detail ?? {});
}

function _handleCollectionFinished() {
  if (_isImproveSearchContext) {
    getApi()?.notify_manual_download_complete();
    document.dispatchEvent(
      new CustomEvent('playDownloaderInternal:improveSearchComplete'),
    );
    _isImproveSearchContext = false;
  }
}

// --- Inicializacao ----------------------------------------------------------

/**
 * Registra todos os listeners de eventos DOM e aplica o estado inicial dos
 * campos dependentes. Chamada automaticamente em DOMContentLoaded.
 */
function initManualDownload() {
  // Chips de artistas: Enter no input e clique no botao '+'
  const artistInput = document.getElementById(MANUAL_ARTISTS_INPUT_ID);
  if (artistInput) {
    artistInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        addArtist(artistInput.value);
      }
    });
  }

  const addArtistBtn = document.getElementById(MANUAL_ARTISTS_ADD_BTN_ID);
  if (addArtistBtn) {
    addArtistBtn.addEventListener('click', () => {
      const input = document.getElementById(MANUAL_ARTISTS_INPUT_ID);
      addArtist(input ? input.value : '');
    });
  }

  // Dependencias entre campos
  const urlInput = document.getElementById(MANUAL_URL_INPUT_ID);
  if (urlInput) {
    urlInput.addEventListener('input', syncSmartSearchFromUrl);
  }

  const smartSearchSwitch = document.getElementById(MANUAL_SMART_SEARCH_SWITCH_ID);
  if (smartSearchSwitch) {
    smartSearchSwitch.addEventListener('change', syncReviewSearchAvailability);
  }

  // Acao "Selecionar" diretorio de destino
  const chooseOutputDirBtn = document.getElementById(MANUAL_CHOOSE_OUTPUT_DIR_BTN_ID);
  if (chooseOutputDirBtn) {
    chooseOutputDirBtn.addEventListener('click', async () => {
      const result = await getApi()?.choose_output_dir();
      if (result) {
        const outputDirInput = document.getElementById(MANUAL_OUTPUT_DIR_INPUT_ID);
        if (outputDirInput) {
          outputDirInput.value = result;
        }
      }
    });
  }

  // Acao "Iniciar"
  const startBtn = document.getElementById(MANUAL_START_BTN_ID);
  if (startBtn) {
    startBtn.addEventListener('click', () => {
      const formData = buildFormData();
      const validationError = validateForm(formData);
      if (validationError) {
        showPanelBError(validationError);
        return;
      }

      hidePanelBError();
      setFormRunningState(true);
      getApi()?.manual_start_download(formData);
    });
  }

  // Acao "Abortar"
  const abortBtn = document.getElementById(MANUAL_ABORT_BTN_ID);
  if (abortBtn) {
    abortBtn.addEventListener('click', () => {
      getApi()?.manual_abort();
    });
  }

  // Contexto "Melhorar Busca": preencher formulario ao receber o pedido
  document.addEventListener('playDownloader:improveSearchRequested', _handleImproveSearchRequested);

  // Contexto "Melhorar Busca": notificar backend quando download manual conclui
  document.addEventListener('playDownloader:collectionFinished', _handleCollectionFinished);

  // Aplicar estado inicial dos campos dependentes
  syncSmartSearchFromUrl();
  syncReviewSearchAvailability();
}

document.addEventListener('DOMContentLoaded', initManualDownload);

// Exposto para reuso por outros modulos deste mesmo fluxo (manual-summary-panel.js)
// sem duplicar a lista CONFIG_FIELD_IDS.
window.playDownloaderManualDownload = { setFormRunningState };

// ---------------------------------------------------------------------------
// Exportacoes para testes unitarios
// As exportacoes nao alteram o comportamento no browser (type="module" suporta
// export nativo). _resetForTests e util exclusivo de testes, identificado pelo
// prefixo _ e pela remocao dos listeners de documento para garantir isolamento.
// ---------------------------------------------------------------------------
export {
  initManualDownload,
  addArtist,
  removeArtist,
  getArtists,
  renderArtists,
  buildFormData,
  validateForm,
  setFormRunningState,
  fillImproveSearchForm,
  syncSmartSearchFromUrl,
  syncReviewSearchAvailability,
  showPanelBError,
  hidePanelBError,
  getApi,
};

/**
 * Remove os listeners de documento e reseta o estado do modulo.
 * Uso exclusivo em testes de unidade para garantir isolamento entre casos.
 * @internal
 */
export function _resetForTests() {
  _artists = [];
  _isImproveSearchContext = false;
  document.removeEventListener('playDownloader:improveSearchRequested', _handleImproveSearchRequested);
  document.removeEventListener('playDownloader:collectionFinished', _handleCollectionFinished);
}
