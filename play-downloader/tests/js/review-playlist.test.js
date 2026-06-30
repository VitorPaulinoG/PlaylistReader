/**
 * tests/js/review-playlist.test.js
 *
 * Testes unitarios de play_downloader/ui/web/js/review-playlist.js.
 *
 * Estrategia de isolamento:
 *   - O modulo e importado uma unica vez no topo do arquivo.
 *   - beforeEach: (1) reseta o DOM com os elementos necessarios,
 *     (2) chama _resetForTests() para limpar listeners de documento
 *     acumulados, (3) chama initReviewPlaylist() para registrar
 *     listeners frescos na nova arvore DOM.
 *   - window.pywebview e limpo apos cada teste que o utiliza.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import {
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
  _resetForTests,
} from '../../play_downloader/ui/web/js/review-playlist.js';

// ---------------------------------------------------------------------------
// HTML fixture com todos os elementos da aba Revisar Playlist
// ---------------------------------------------------------------------------

function createReviewPlaylistHTML() {
  return `
    <input type="text" id="review-yaml-path-input" readonly />
    <input type="text" id="review-output-dir-input" readonly />
    <button type="button" id="review-choose-yaml-button">Selecionar</button>
    <button type="button" id="review-choose-output-dir-button">Selecionar</button>
    <button type="button" id="review-start-button" disabled>Revisar</button>
    <p id="review-panel-b-error" class="is-hidden" role="alert"></p>
    <section id="review-result-panel" class="is-hidden">
      <p id="review-result-loading" class="is-hidden">Calculando...</p>
      <p id="review-result-empty" class="is-hidden">Nenhuma faixa faltante.</p>
      <table id="review-result-table" class="is-hidden">
        <thead>
          <tr>
            <th scope="col">Posição</th>
            <th scope="col">Título</th>
            <th scope="col">Artistas</th>
          </tr>
        </thead>
        <tbody id="review-result-tbody"></tbody>
      </table>
    </section>
  `;
}

// ---------------------------------------------------------------------------
// Setup / teardown
// ---------------------------------------------------------------------------

beforeEach(() => {
  document.body.innerHTML = createReviewPlaylistHTML();
  _resetForTests();
  initReviewPlaylist();
});

afterEach(() => {
  delete window.pywebview;
});

// ---------------------------------------------------------------------------
// getApi
// ---------------------------------------------------------------------------

describe('getApi', () => {
  it('returns null when window.pywebview is not defined', () => {
    delete window.pywebview;
    expect(getApi()).toBeNull();
  });

  it('returns null when window.pywebview.api is not defined', () => {
    window.pywebview = {};
    expect(getApi()).toBeNull();
  });

  it('returns the api object when available', () => {
    const fakeApi = { review_start: vi.fn() };
    window.pywebview = { api: fakeApi };
    expect(getApi()).toBe(fakeApi);
  });
});

// ---------------------------------------------------------------------------
// showError / hideError
// ---------------------------------------------------------------------------

describe('showError', () => {
  it('removes is-hidden and sets textContent', () => {
    const errorEl = document.getElementById('review-panel-b-error');
    showError('Erro de teste');
    expect(errorEl.classList.contains('is-hidden')).toBe(false);
    expect(errorEl.textContent).toBe('Erro de teste');
  });

  it('does not throw when error element does not exist', () => {
    document.getElementById('review-panel-b-error').remove();
    expect(() => showError('mensagem')).not.toThrow();
  });
});

describe('hideError', () => {
  it('adds is-hidden and clears textContent', () => {
    const errorEl = document.getElementById('review-panel-b-error');
    errorEl.textContent = 'algum erro';
    errorEl.classList.remove('is-hidden');

    hideError();
    expect(errorEl.classList.contains('is-hidden')).toBe(true);
    expect(errorEl.textContent).toBe('');
  });

  it('does not throw when error element does not exist', () => {
    document.getElementById('review-panel-b-error').remove();
    expect(() => hideError()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// syncStartButtonState
// ---------------------------------------------------------------------------

describe('syncStartButtonState', () => {
  it('keeps start button disabled when both inputs are empty', () => {
    const startButton = document.getElementById('review-start-button');
    syncStartButtonState();
    expect(startButton.disabled).toBe(true);
  });

  it('keeps start button disabled when only yaml input is filled', () => {
    document.getElementById('review-yaml-path-input').value = '/path/to/playlist.yaml';
    const startButton = document.getElementById('review-start-button');
    syncStartButtonState();
    expect(startButton.disabled).toBe(true);
  });

  it('keeps start button disabled when only output dir is filled', () => {
    document.getElementById('review-output-dir-input').value = '/path/to/dir';
    const startButton = document.getElementById('review-start-button');
    syncStartButtonState();
    expect(startButton.disabled).toBe(true);
  });

  it('enables start button when both inputs are filled', () => {
    document.getElementById('review-yaml-path-input').value = '/path/to/playlist.yaml';
    document.getElementById('review-output-dir-input').value = '/path/to/dir';
    const startButton = document.getElementById('review-start-button');
    syncStartButtonState();
    expect(startButton.disabled).toBe(false);
  });

  it('disables start button again when a field is cleared after being filled', () => {
    const yamlInput = document.getElementById('review-yaml-path-input');
    const outputDirInput = document.getElementById('review-output-dir-input');
    const startButton = document.getElementById('review-start-button');

    yamlInput.value = '/path/to/playlist.yaml';
    outputDirInput.value = '/path/to/dir';
    syncStartButtonState();
    expect(startButton.disabled).toBe(false);

    yamlInput.value = '';
    syncStartButtonState();
    expect(startButton.disabled).toBe(true);
  });

  it('does not throw when start button does not exist', () => {
    document.getElementById('review-start-button').remove();
    expect(() => syncStartButtonState()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// setReviewRunningState
// ---------------------------------------------------------------------------

describe('setReviewRunningState', () => {
  it('disables all form field buttons when isRunning=true', () => {
    setReviewRunningState(true);
    expect(document.getElementById('review-choose-yaml-button').disabled).toBe(true);
    expect(document.getElementById('review-choose-output-dir-button').disabled).toBe(true);
    expect(document.getElementById('review-start-button').disabled).toBe(true);
  });

  it('enables all form field buttons when isRunning=false', () => {
    setReviewRunningState(true);
    setReviewRunningState(false);
    expect(document.getElementById('review-choose-yaml-button').disabled).toBe(false);
    expect(document.getElementById('review-choose-output-dir-button').disabled).toBe(false);
    expect(document.getElementById('review-start-button').disabled).toBe(false);
  });

  it('does not throw when a field element does not exist', () => {
    document.getElementById('review-choose-yaml-button').remove();
    expect(() => setReviewRunningState(true)).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// setResultPanelState
// ---------------------------------------------------------------------------

describe('setResultPanelState', () => {
  it("state='hidden': adds is-hidden to result panel", () => {
    const resultPanel = document.getElementById('review-result-panel');
    resultPanel.classList.remove('is-hidden');

    setResultPanelState('hidden');
    expect(resultPanel.classList.contains('is-hidden')).toBe(true);
  });

  it("state='loading': result panel visible, loading visible, empty and table hidden", () => {
    setResultPanelState('loading');

    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-loading').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-empty').classList.contains('is-hidden')).toBe(true);
    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(true);
  });

  it("state='empty': result panel visible, empty visible, loading and table hidden", () => {
    setResultPanelState('empty');

    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-loading').classList.contains('is-hidden')).toBe(true);
    expect(document.getElementById('review-result-empty').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(true);
  });

  it("state='table': result panel visible, table visible, loading and empty hidden", () => {
    setResultPanelState('table');

    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-loading').classList.contains('is-hidden')).toBe(true);
    expect(document.getElementById('review-result-empty').classList.contains('is-hidden')).toBe(true);
    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(false);
  });

  it('transitions correctly from loading to table', () => {
    setResultPanelState('loading');
    setResultPanelState('table');

    expect(document.getElementById('review-result-loading').classList.contains('is-hidden')).toBe(true);
    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(false);
  });

  it('transitions correctly from table to hidden', () => {
    setResultPanelState('table');
    setResultPanelState('hidden');

    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(true);
  });

  it('does not throw when result panel element does not exist', () => {
    document.getElementById('review-result-panel').remove();
    expect(() => setResultPanelState('loading')).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// renderMissingTracks
// ---------------------------------------------------------------------------

describe('renderMissingTracks', () => {
  it('clears tbody when called with empty array', () => {
    const tbody = document.getElementById('review-result-tbody');
    const existingRow = document.createElement('tr');
    tbody.appendChild(existingRow);

    renderMissingTracks([]);
    expect(tbody.children).toHaveLength(0);
  });

  it('renders one row per track with 3 cells', () => {
    renderMissingTracks([
      { position: 1, title: 'Song A', artists: ['Artist 1'] },
      { position: 2, title: 'Song B', artists: ['Artist 2', 'Artist 3'] },
    ]);

    const tbody = document.getElementById('review-result-tbody');
    expect(tbody.querySelectorAll('tr')).toHaveLength(2);

    const firstRow = tbody.querySelectorAll('tr')[0];
    const cells = firstRow.querySelectorAll('td');
    expect(cells).toHaveLength(3);
    expect(cells[0].textContent).toBe('1');
    expect(cells[1].textContent).toBe('Song A');
    expect(cells[2].textContent).toBe('Artist 1');
  });

  it('renders multiple artists joined by comma and space', () => {
    renderMissingTracks([
      { position: 3, title: 'Collab Track', artists: ['Artist A', 'Artist B', 'Artist C'] },
    ]);

    const cells = document.querySelectorAll('#review-result-tbody tr td');
    expect(cells[2].textContent).toBe('Artist A, Artist B, Artist C');
  });

  it('renders empty string for missing position (null)', () => {
    renderMissingTracks([{ position: null, title: 'No Position', artists: ['Artist'] }]);
    const cells = document.querySelectorAll('#review-result-tbody tr td');
    expect(cells[0].textContent).toBe('');
  });

  it('renders empty string for missing title (undefined)', () => {
    renderMissingTracks([{ position: 1, artists: ['Artist'] }]);
    const cells = document.querySelectorAll('#review-result-tbody tr td');
    expect(cells[1].textContent).toBe('');
  });

  it('handles artists as a string (non-array fallback)', () => {
    renderMissingTracks([{ position: 1, title: 'Track', artists: 'Solo Artist' }]);
    const cells = document.querySelectorAll('#review-result-tbody tr td');
    expect(cells[2].textContent).toBe('Solo Artist');
  });

  it('handles undefined artists', () => {
    renderMissingTracks([{ position: 1, title: 'Track' }]);
    const cells = document.querySelectorAll('#review-result-tbody tr td');
    expect(cells[2].textContent).toBe('');
  });

  it('clears previous tracks before rendering new ones', () => {
    renderMissingTracks([{ position: 1, title: 'First', artists: ['A'] }]);
    renderMissingTracks([
      { position: 2, title: 'Second', artists: ['B'] },
      { position: 3, title: 'Third', artists: ['C'] },
    ]);

    const tbody = document.getElementById('review-result-tbody');
    expect(tbody.querySelectorAll('tr')).toHaveLength(2);
    expect(tbody.querySelectorAll('tr')[0].querySelectorAll('td')[1].textContent).toBe('Second');
  });

  it('does not throw when tbody does not exist', () => {
    document.getElementById('review-result-tbody').remove();
    expect(() => renderMissingTracks([{ position: 1, title: 'X', artists: [] }])).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// onReviewStarted
// ---------------------------------------------------------------------------

describe('onReviewStarted', () => {
  it('hides error, disables buttons and shows loading panel', () => {
    const errorEl = document.getElementById('review-panel-b-error');
    errorEl.textContent = 'erro anterior';
    errorEl.classList.remove('is-hidden');

    const event = new CustomEvent('playDownloader:reviewStarted', {
      detail: { playlistName: 'My Playlist', totalTracks: 10 },
    });
    onReviewStarted(event);

    expect(errorEl.classList.contains('is-hidden')).toBe(true);
    expect(errorEl.textContent).toBe('');
    expect(document.getElementById('review-start-button').disabled).toBe(true);
    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-loading').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(true);
    expect(document.getElementById('review-result-empty').classList.contains('is-hidden')).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// onReviewFinished
// ---------------------------------------------------------------------------

describe('onReviewFinished', () => {
  it('re-enables buttons and shows empty state when missingTracks is empty array', () => {
    document.getElementById('review-yaml-path-input').value = '/path/playlist.yaml';
    document.getElementById('review-output-dir-input').value = '/path/dir';
    setReviewRunningState(true);

    const event = new CustomEvent('playDownloader:reviewFinished', {
      detail: { playlistName: 'P', totalTracks: 5, missingCount: 0, foundCount: 5, missingTracks: [] },
    });
    onReviewFinished(event);

    expect(document.getElementById('review-start-button').disabled).toBe(false);
    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-empty').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(true);
  });

  it('shows table and renders tracks when missingTracks has items', () => {
    setReviewRunningState(true);

    const event = new CustomEvent('playDownloader:reviewFinished', {
      detail: {
        playlistName: 'P',
        totalTracks: 3,
        missingCount: 1,
        foundCount: 2,
        missingTracks: [{ position: 1, title: 'Missing Song', artists: ['Artist X'] }],
      },
    });
    onReviewFinished(event);

    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-empty').classList.contains('is-hidden')).toBe(true);

    const rows = document.querySelectorAll('#review-result-tbody tr');
    expect(rows).toHaveLength(1);
    const cells = rows[0].querySelectorAll('td');
    expect(cells[1].textContent).toBe('Missing Song');
  });

  it('handles undefined missingTracks gracefully (treats as empty)', () => {
    const event = new CustomEvent('playDownloader:reviewFinished', {
      detail: { playlistName: 'P', totalTracks: 2 },
    });
    expect(() => onReviewFinished(event)).not.toThrow();
    expect(document.getElementById('review-result-empty').classList.contains('is-hidden')).toBe(false);
  });

  it('calls syncStartButtonState to re-evaluate start button', () => {
    document.getElementById('review-yaml-path-input').value = '';
    document.getElementById('review-output-dir-input').value = '';
    setReviewRunningState(false);

    const event = new CustomEvent('playDownloader:reviewFinished', {
      detail: { missingTracks: [] },
    });
    onReviewFinished(event);

    expect(document.getElementById('review-start-button').disabled).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// onReviewError
// ---------------------------------------------------------------------------

describe('onReviewError', () => {
  it('re-enables buttons, shows error message and hides result panel', () => {
    document.getElementById('review-yaml-path-input').value = '/a.yaml';
    document.getElementById('review-output-dir-input').value = '/dir';
    setReviewRunningState(true);
    setResultPanelState('loading');

    const event = new CustomEvent('playDownloader:reviewError', {
      detail: { message: 'YAML inválido.' },
    });
    onReviewError(event);

    expect(document.getElementById('review-start-button').disabled).toBe(false);
    const errorEl = document.getElementById('review-panel-b-error');
    expect(errorEl.classList.contains('is-hidden')).toBe(false);
    expect(errorEl.textContent).toBe('YAML inválido.');
    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(true);
  });

  it('uses fallback message when event.detail.message is undefined', () => {
    const event = new CustomEvent('playDownloader:reviewError', {
      detail: {},
    });
    onReviewError(event);

    const errorEl = document.getElementById('review-panel-b-error');
    expect(errorEl.textContent).toBe('Erro desconhecido.');
  });

  it('handles missing detail gracefully using fallback message', () => {
    const event = new CustomEvent('playDownloader:reviewError');
    expect(() => onReviewError(event)).not.toThrow();
    const errorEl = document.getElementById('review-panel-b-error');
    expect(errorEl.textContent).toBe('Erro desconhecido.');
  });
});

// ---------------------------------------------------------------------------
// initReviewPlaylist — click no botao "Selecionar YAML"
// ---------------------------------------------------------------------------

describe('initReviewPlaylist — choose yaml button', () => {
  it('fills yaml input and calls syncStartButtonState after successful selection', async () => {
    const fakeApi = { choose_yaml_file: vi.fn().mockResolvedValue('/path/to/playlist.yaml') };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-choose-yaml-button').click();
    await vi.waitFor(() => {
      expect(document.getElementById('review-yaml-path-input').value).toBe('/path/to/playlist.yaml');
    });
  });

  it('does not change yaml input when path is falsy (cancelamento)', async () => {
    const fakeApi = { choose_yaml_file: vi.fn().mockResolvedValue(null) };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-yaml-path-input').value = '/existing/path.yaml';
    document.getElementById('review-choose-yaml-button').click();
    await vi.waitFor(() => {
      expect(fakeApi.choose_yaml_file).toHaveBeenCalledOnce();
    });
    expect(document.getElementById('review-yaml-path-input').value).toBe('/existing/path.yaml');
  });

  it('does not call api when pywebview is unavailable', async () => {
    delete window.pywebview;
    document.getElementById('review-choose-yaml-button').click();
    // Should not throw and yaml input remains empty
    expect(document.getElementById('review-yaml-path-input').value).toBe('');
  });
});

// ---------------------------------------------------------------------------
// initReviewPlaylist — click no botao "Selecionar Diretorio"
// ---------------------------------------------------------------------------

describe('initReviewPlaylist — choose output dir button', () => {
  it('fills output dir input after successful selection', async () => {
    const fakeApi = { choose_output_dir: vi.fn().mockResolvedValue('/path/to/output') };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-choose-output-dir-button').click();
    await vi.waitFor(() => {
      expect(document.getElementById('review-output-dir-input').value).toBe('/path/to/output');
    });
  });

  it('does not change output dir input when path is falsy (cancelamento)', async () => {
    const fakeApi = { choose_output_dir: vi.fn().mockResolvedValue(undefined) };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-output-dir-input').value = '/existing/dir';
    document.getElementById('review-choose-output-dir-button').click();
    await vi.waitFor(() => {
      expect(fakeApi.choose_output_dir).toHaveBeenCalledOnce();
    });
    expect(document.getElementById('review-output-dir-input').value).toBe('/existing/dir');
  });

  it('enables start button when both fields are filled after dir selection', async () => {
    document.getElementById('review-yaml-path-input').value = '/path/playlist.yaml';
    const fakeApi = { choose_output_dir: vi.fn().mockResolvedValue('/path/output') };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-choose-output-dir-button').click();
    await vi.waitFor(() => {
      expect(document.getElementById('review-start-button').disabled).toBe(false);
    });
  });
});

// ---------------------------------------------------------------------------
// initReviewPlaylist — click no botao "Revisar"
// ---------------------------------------------------------------------------

describe('initReviewPlaylist — start button click', () => {
  it('calls api.review_start with correct form data when both fields are filled', () => {
    const fakeApi = { review_start: vi.fn() };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-yaml-path-input').value = '/path/playlist.yaml';
    document.getElementById('review-output-dir-input').value = '/path/output';
    document.getElementById('review-start-button').disabled = false;

    document.getElementById('review-start-button').click();

    expect(fakeApi.review_start).toHaveBeenCalledOnce();
    expect(fakeApi.review_start).toHaveBeenCalledWith({
      yaml_path: '/path/playlist.yaml',
      output_dir: '/path/output',
    });
  });

  it('shows error and does not call api when yaml path is empty', () => {
    const fakeApi = { review_start: vi.fn() };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-yaml-path-input').value = '';
    document.getElementById('review-output-dir-input').value = '/path/output';
    document.getElementById('review-start-button').disabled = false;

    document.getElementById('review-start-button').click();

    expect(fakeApi.review_start).not.toHaveBeenCalled();
    expect(document.getElementById('review-panel-b-error').classList.contains('is-hidden')).toBe(false);
  });

  it('shows error and does not call api when output dir is empty', () => {
    const fakeApi = { review_start: vi.fn() };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-yaml-path-input').value = '/path/playlist.yaml';
    document.getElementById('review-output-dir-input').value = '';
    document.getElementById('review-start-button').disabled = false;

    document.getElementById('review-start-button').click();

    expect(fakeApi.review_start).not.toHaveBeenCalled();
    const errorEl = document.getElementById('review-panel-b-error');
    expect(errorEl.classList.contains('is-hidden')).toBe(false);
    expect(errorEl.textContent).toBe('Selecione o YAML e o diretório.');
  });

  it('hides error before calling api.review_start when form is valid', () => {
    const fakeApi = { review_start: vi.fn() };
    window.pywebview = { api: fakeApi };

    const errorEl = document.getElementById('review-panel-b-error');
    errorEl.textContent = 'erro anterior';
    errorEl.classList.remove('is-hidden');

    document.getElementById('review-yaml-path-input').value = '/path/playlist.yaml';
    document.getElementById('review-output-dir-input').value = '/path/output';
    document.getElementById('review-start-button').disabled = false;

    document.getElementById('review-start-button').click();

    expect(errorEl.classList.contains('is-hidden')).toBe(true);
    expect(fakeApi.review_start).toHaveBeenCalledOnce();
  });

  it('does not call api when pywebview is unavailable', () => {
    delete window.pywebview;

    document.getElementById('review-yaml-path-input').value = '/path/playlist.yaml';
    document.getElementById('review-output-dir-input').value = '/path/output';
    document.getElementById('review-start-button').disabled = false;

    expect(() => document.getElementById('review-start-button').click()).not.toThrow();
  });

  it('calls api.review_start without await (fire-and-forget — returns undefined synchronously)', () => {
    // review_start is NOT async — the test verifies it is called synchronously
    let called = false;
    const fakeApi = {
      review_start: vi.fn(() => {
        called = true;
      }),
    };
    window.pywebview = { api: fakeApi };

    document.getElementById('review-yaml-path-input').value = '/p.yaml';
    document.getElementById('review-output-dir-input').value = '/dir';
    document.getElementById('review-start-button').disabled = false;

    document.getElementById('review-start-button').click();
    expect(called).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// Integracao via dispatchEvent — eventos Python → JS
// ---------------------------------------------------------------------------

describe('document event integration', () => {
  it('onReviewStarted is triggered by dispatched playDownloader:reviewStarted event', () => {
    document.dispatchEvent(
      new CustomEvent('playDownloader:reviewStarted', {
        detail: { playlistName: 'Test', totalTracks: 5 },
      }),
    );

    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-result-loading').classList.contains('is-hidden')).toBe(false);
    expect(document.getElementById('review-start-button').disabled).toBe(true);
  });

  it('onReviewFinished is triggered by dispatched playDownloader:reviewFinished event', () => {
    document.getElementById('review-yaml-path-input').value = '/a.yaml';
    document.getElementById('review-output-dir-input').value = '/dir';

    document.dispatchEvent(
      new CustomEvent('playDownloader:reviewFinished', {
        detail: { missingTracks: [{ position: 1, title: 'Track', artists: ['Art'] }] },
      }),
    );

    expect(document.getElementById('review-result-table').classList.contains('is-hidden')).toBe(false);
    expect(document.querySelectorAll('#review-result-tbody tr')).toHaveLength(1);
  });

  it('onReviewError is triggered by dispatched playDownloader:reviewError event', () => {
    document.dispatchEvent(
      new CustomEvent('playDownloader:reviewError', {
        detail: { message: 'Diretório não encontrado.' },
      }),
    );

    const errorEl = document.getElementById('review-panel-b-error');
    expect(errorEl.classList.contains('is-hidden')).toBe(false);
    expect(errorEl.textContent).toBe('Diretório não encontrado.');
    expect(document.getElementById('review-result-panel').classList.contains('is-hidden')).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// Robustez — elementos ausentes do DOM
// ---------------------------------------------------------------------------

describe('robustness when DOM elements are missing', () => {
  it('syncStartButtonState does not throw when yaml input is missing', () => {
    document.getElementById('review-yaml-path-input').remove();
    expect(() => syncStartButtonState()).not.toThrow();
  });

  it('setResultPanelState does not throw when child elements are missing', () => {
    document.getElementById('review-result-loading').remove();
    document.getElementById('review-result-empty').remove();
    document.getElementById('review-result-table').remove();
    expect(() => setResultPanelState('loading')).not.toThrow();
  });

  it('onReviewFinished does not throw when tbody is missing', () => {
    document.getElementById('review-result-tbody').remove();
    const event = new CustomEvent('playDownloader:reviewFinished', {
      detail: { missingTracks: [{ position: 1, title: 'X', artists: [] }] },
    });
    expect(() => onReviewFinished(event)).not.toThrow();
  });
});
