/**
 * tests/js/manual-download.test.js
 *
 * Testes unitarios de play_downloader/ui/web/js/manual-download.js.
 *
 * Estrategia de isolamento:
 *   - O modulo e importado uma unica vez no topo do arquivo.
 *   - beforeEach: (1) reseta o DOM com os elementos necessarios,
 *     (2) chama _resetForTests() para limpar estado e remover listeners de
 *     documento acumulados, (3) chama initManualDownload() para registrar
 *     listeners frescos na nova arvore DOM.
 *   - window.pywebview e limpo apos cada teste que o utiliza para nao
 *     vazar mocks entre testes.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import {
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
  _resetForTests,
} from '../../play_downloader/ui/web/js/manual-download.js';

// ---------------------------------------------------------------------------
// HTML fixture com todos os elementos necessarios ao modulo
// ---------------------------------------------------------------------------

function createManualDownloadHTML() {
  return `
    <input type="text" id="manual-title-input" />
    <input type="text" id="manual-artists-input" />
    <button type="button" id="manual-artists-add-button">+</button>
    <div id="manual-artists-chips" class="artists-chips-field__chips"></div>
    <input type="text" id="manual-album-input" />
    <input type="number" id="manual-position-input" />
    <input type="text" id="manual-url-input" />
    <input type="text" id="manual-output-dir-input" />
    <button type="button" id="manual-choose-output-dir-button">Selecionar</button>
    <p id="manual-panel-b-error" class="is-hidden"></p>
    <input type="checkbox" id="manual-smart-search-switch" />
    <input type="checkbox" id="manual-review-search-checkbox" disabled />
    <button type="button" id="manual-start-download-button">Iniciar</button>
    <button type="button" id="manual-abort-download-button" disabled>Abortar</button>
  `;
}

// ---------------------------------------------------------------------------
// Setup / teardown
// ---------------------------------------------------------------------------

beforeEach(() => {
  document.body.innerHTML = createManualDownloadHTML();
  _resetForTests();
  initManualDownload();
});

afterEach(() => {
  // Garantir que window.pywebview nao vaze entre testes
  delete window.pywebview;
});

// ---------------------------------------------------------------------------
// addArtist
// ---------------------------------------------------------------------------

describe('addArtist', () => {
  it('adds an artist and creates a chip in the DOM', () => {
    addArtist('The Beatles');

    expect(getArtists()).toEqual(['The Beatles']);
    const chips = document.querySelectorAll('.artist-chip');
    expect(chips).toHaveLength(1);
    expect(chips[0].querySelector('.artist-chip__text').textContent).toBe('The Beatles');
  });

  it('clears the artists input after adding', () => {
    const input = document.getElementById('manual-artists-input');
    input.value = 'The Beatles';
    addArtist('The Beatles');
    expect(input.value).toBe('');
  });

  it('trims whitespace from artist name', () => {
    addArtist('  Led Zeppelin  ');
    expect(getArtists()).toEqual(['Led Zeppelin']);
  });

  it('does not add blank artist (empty string)', () => {
    addArtist('');
    expect(getArtists()).toHaveLength(0);
  });

  it('does not add blank artist (whitespace only)', () => {
    addArtist('   ');
    expect(getArtists()).toHaveLength(0);
  });

  it('does not add null/undefined artist', () => {
    addArtist(null);
    addArtist(undefined);
    expect(getArtists()).toHaveLength(0);
  });

  it('does not add duplicate artist (exact match)', () => {
    addArtist('Beatles');
    addArtist('Beatles');
    expect(getArtists()).toHaveLength(1);
  });

  it('treats differently-cased names as distinct artists (case-sensitive)', () => {
    addArtist('Beatles');
    addArtist('beatles');
    expect(getArtists()).toHaveLength(2);
    expect(getArtists()).toEqual(['Beatles', 'beatles']);
  });

  it('does not render chip when no chips container exists', () => {
    document.getElementById('manual-artists-chips').remove();
    expect(() => addArtist('Artist')).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// removeArtist
// ---------------------------------------------------------------------------

describe('removeArtist', () => {
  it('removes artist at given index', () => {
    addArtist('Artist A');
    addArtist('Artist B');
    removeArtist(0);
    expect(getArtists()).toEqual(['Artist B']);
  });

  it('re-renders chips after removal', () => {
    addArtist('Artist A');
    addArtist('Artist B');
    removeArtist(0);
    expect(document.querySelectorAll('.artist-chip')).toHaveLength(1);
    expect(document.querySelector('.artist-chip__text').textContent).toBe('Artist B');
  });

  it('can remove the last remaining artist', () => {
    addArtist('Solo Artist');
    removeArtist(0);
    expect(getArtists()).toHaveLength(0);
    expect(document.querySelectorAll('.artist-chip')).toHaveLength(0);
  });
});

// ---------------------------------------------------------------------------
// getArtists
// ---------------------------------------------------------------------------

describe('getArtists', () => {
  it('returns empty array initially', () => {
    expect(getArtists()).toEqual([]);
  });

  it('returns a copy of the internal artists array', () => {
    addArtist('Artist A');
    const copy = getArtists();
    copy.push('Injected');
    expect(getArtists()).toHaveLength(1);
  });

  it('reflects artists in insertion order', () => {
    addArtist('C');
    addArtist('A');
    addArtist('B');
    expect(getArtists()).toEqual(['C', 'A', 'B']);
  });
});

// ---------------------------------------------------------------------------
// renderArtists
// ---------------------------------------------------------------------------

describe('renderArtists', () => {
  it('renders one chip per artist with correct text', () => {
    addArtist('First');
    addArtist('Second');
    const texts = [...document.querySelectorAll('.artist-chip__text')].map(
      (el) => el.textContent,
    );
    expect(texts).toEqual(['First', 'Second']);
  });

  it('chip remove button has accessible aria-label', () => {
    addArtist('Artist');
    const btn = document.querySelector('.artist-chip__remove');
    expect(btn.getAttribute('aria-label')).toBe('Remover artista');
  });

  it('chip remove button shows × symbol', () => {
    addArtist('Artist');
    expect(document.querySelector('.artist-chip__remove').textContent).toBe('×');
  });

  it('remove button click triggers removeArtist for correct index', () => {
    addArtist('Alpha');
    addArtist('Beta');
    document.querySelectorAll('.artist-chip__remove')[0].click();
    expect(getArtists()).toEqual(['Beta']);
  });

  it('does not throw when chips container is absent', () => {
    document.getElementById('manual-artists-chips').remove();
    expect(() => renderArtists()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// Botao '+' e tecla Enter no input de artistas
// ---------------------------------------------------------------------------

describe('add button and Enter key', () => {
  it('clicking add button adds artist from input value', () => {
    document.getElementById('manual-artists-input').value = 'Click Artist';
    document.getElementById('manual-artists-add-button').click();
    expect(getArtists()).toContain('Click Artist');
    expect(document.getElementById('manual-artists-input').value).toBe('');
  });

  it('pressing Enter in artists input adds the artist', () => {
    const input = document.getElementById('manual-artists-input');
    input.value = 'Enter Artist';
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    expect(getArtists()).toContain('Enter Artist');
    expect(input.value).toBe('');
  });

  it('pressing other keys in artists input does not add artist', () => {
    const input = document.getElementById('manual-artists-input');
    input.value = 'Partial';
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'a', bubbles: true }));
    expect(getArtists()).toHaveLength(0);
  });
});

// ---------------------------------------------------------------------------
// syncSmartSearchFromUrl (BR-021)
// ---------------------------------------------------------------------------

describe('syncSmartSearchFromUrl (BR-021)', () => {
  it('disables and unchecks smart-search when url input has a value', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    smartSwitch.checked = true;
    const urlInput = document.getElementById('manual-url-input');
    urlInput.value = 'https://youtube.com/watch?v=abc';
    urlInput.dispatchEvent(new Event('input'));
    expect(smartSwitch.disabled).toBe(true);
    expect(smartSwitch.checked).toBe(false);
  });

  it('re-enables smart-search when url input is cleared', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    const urlInput = document.getElementById('manual-url-input');
    urlInput.value = 'https://youtube.com/watch?v=abc';
    urlInput.dispatchEvent(new Event('input'));
    urlInput.value = '';
    urlInput.dispatchEvent(new Event('input'));
    expect(smartSwitch.disabled).toBe(false);
  });

  it('does not uncheck smart-search when url is cleared (user may have checked it)', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    const urlInput = document.getElementById('manual-url-input');
    urlInput.value = 'https://example.com';
    urlInput.dispatchEvent(new Event('input'));
    urlInput.value = '';
    urlInput.dispatchEvent(new Event('input'));
    // Switch is re-enabled; checked state is whatever the user set before
    expect(smartSwitch.disabled).toBe(false);
  });

  it('disabling smart-search via url also disables review-search (cascades)', () => {
    const urlInput = document.getElementById('manual-url-input');
    urlInput.value = 'https://example.com';
    urlInput.dispatchEvent(new Event('input'));
    expect(document.getElementById('manual-review-search-checkbox').disabled).toBe(true);
  });

  it('direct call works without url-input element present', () => {
    document.getElementById('manual-url-input').remove();
    expect(() => syncSmartSearchFromUrl()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// syncReviewSearchAvailability (BR-002)
// ---------------------------------------------------------------------------

describe('syncReviewSearchAvailability (BR-002)', () => {
  it('enables review-search when smart-search is checked', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    smartSwitch.checked = true;
    smartSwitch.dispatchEvent(new Event('change'));
    expect(document.getElementById('manual-review-search-checkbox').disabled).toBe(false);
  });

  it('disables review-search when smart-search is unchecked', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    smartSwitch.checked = true;
    smartSwitch.dispatchEvent(new Event('change'));
    smartSwitch.checked = false;
    smartSwitch.dispatchEvent(new Event('change'));
    expect(document.getElementById('manual-review-search-checkbox').disabled).toBe(true);
  });

  it('unchecks review-search when smart-search is turned off', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    const reviewCheckbox = document.getElementById('manual-review-search-checkbox');
    smartSwitch.checked = true;
    smartSwitch.dispatchEvent(new Event('change'));
    reviewCheckbox.checked = true;
    smartSwitch.checked = false;
    smartSwitch.dispatchEvent(new Event('change'));
    expect(reviewCheckbox.checked).toBe(false);
  });

  it('disables review-search when smart-search is checked but disabled', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    smartSwitch.checked = true;
    smartSwitch.disabled = true;
    syncReviewSearchAvailability();
    expect(document.getElementById('manual-review-search-checkbox').disabled).toBe(true);
  });

  it('does not throw when elements are absent', () => {
    document.getElementById('manual-smart-search-switch').remove();
    expect(() => syncReviewSearchAvailability()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// showPanelBError / hidePanelBError
// ---------------------------------------------------------------------------

describe('showPanelBError', () => {
  it('removes is-hidden and sets textContent', () => {
    showPanelBError('Mensagem de erro');
    const el = document.getElementById('manual-panel-b-error');
    expect(el.classList.contains('is-hidden')).toBe(false);
    expect(el.textContent).toBe('Mensagem de erro');
  });

  it('does not throw when error element is absent', () => {
    document.getElementById('manual-panel-b-error').remove();
    expect(() => showPanelBError('Erro')).not.toThrow();
  });
});

describe('hidePanelBError', () => {
  it('adds is-hidden and clears textContent', () => {
    showPanelBError('Erro anterior');
    hidePanelBError();
    const el = document.getElementById('manual-panel-b-error');
    expect(el.classList.contains('is-hidden')).toBe(true);
    expect(el.textContent).toBe('');
  });

  it('does not throw when error element is absent', () => {
    document.getElementById('manual-panel-b-error').remove();
    expect(() => hidePanelBError()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// validateForm
// ---------------------------------------------------------------------------

describe('validateForm', () => {
  it('returns error message when title is empty', () => {
    const err = validateForm({ title: '', artists: ['A'], output_dir: '/music' });
    expect(err).toBe('Título é obrigatório.');
  });

  it('returns error message when artists array is empty', () => {
    const err = validateForm({ title: 'Song', artists: [], output_dir: '/music' });
    expect(err).toBe('Adicione pelo menos um artista.');
  });

  it('returns error message when output_dir is empty', () => {
    const err = validateForm({ title: 'Song', artists: ['A'], output_dir: '' });
    expect(err).toBe('Selecione um diretório de destino.');
  });

  it('returns null when all required fields are present', () => {
    const err = validateForm({ title: 'Song', artists: ['A'], output_dir: '/music' });
    expect(err).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// buildFormData
// ---------------------------------------------------------------------------

describe('buildFormData', () => {
  it('trims whitespace from title', () => {
    document.getElementById('manual-title-input').value = '  My Song  ';
    expect(buildFormData().title).toBe('My Song');
  });

  it('includes artists from current state', () => {
    addArtist('Artist One');
    expect(buildFormData().artists).toContain('Artist One');
  });

  it('normalizes empty album to null', () => {
    document.getElementById('manual-album-input').value = '';
    expect(buildFormData().album).toBeNull();
  });

  it('returns album string when album is filled', () => {
    document.getElementById('manual-album-input').value = 'Abbey Road';
    expect(buildFormData().album).toBe('Abbey Road');
  });

  it('normalizes empty source_url to null', () => {
    document.getElementById('manual-url-input').value = '';
    expect(buildFormData().source_url).toBeNull();
  });

  it('returns source_url string when url is filled', () => {
    document.getElementById('manual-url-input').value = 'https://yt.be/abc';
    expect(buildFormData().source_url).toBe('https://yt.be/abc');
  });

  it('normalizes empty position to null', () => {
    document.getElementById('manual-position-input').value = '';
    expect(buildFormData().position).toBeNull();
  });

  it('parses position string as Number', () => {
    document.getElementById('manual-position-input').value = '5';
    expect(buildFormData().position).toBe(5);
  });

  it('smart_search is false when switch is unchecked', () => {
    expect(buildFormData().smart_search).toBe(false);
  });

  it('smart_search is true when switch is checked and not disabled', () => {
    const sw = document.getElementById('manual-smart-search-switch');
    sw.checked = true;
    sw.disabled = false;
    expect(buildFormData().smart_search).toBe(true);
  });

  it('smart_search is false when switch is checked but disabled (URL present scenario)', () => {
    const sw = document.getElementById('manual-smart-search-switch');
    sw.checked = true;
    sw.disabled = true;
    expect(buildFormData().smart_search).toBe(false);
  });

  it('review_search is false when checkbox is disabled', () => {
    expect(buildFormData().review_search).toBe(false);
  });

  it('review_search is true when checkbox is checked and not disabled', () => {
    const cb = document.getElementById('manual-review-search-checkbox');
    cb.checked = true;
    cb.disabled = false;
    expect(buildFormData().review_search).toBe(true);
  });

  it('review_search is false when checkbox is checked but disabled', () => {
    const cb = document.getElementById('manual-review-search-checkbox');
    cb.checked = true;
    cb.disabled = true;
    expect(buildFormData().review_search).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// setFormRunningState
// ---------------------------------------------------------------------------

describe('setFormRunningState', () => {
  const configFieldIds = [
    'manual-smart-search-switch',
    'manual-review-search-checkbox',
    'manual-title-input',
    'manual-album-input',
    'manual-position-input',
    'manual-url-input',
    'manual-output-dir-input',
    'manual-choose-output-dir-button',
    'manual-artists-input',
    'manual-artists-add-button',
    'manual-start-download-button',
  ];

  it('disables all config fields when isRunning=true', () => {
    setFormRunningState(true);
    for (const id of configFieldIds) {
      expect(document.getElementById(id).disabled, `${id} should be disabled`).toBe(true);
    }
  });

  it('enables abort button when isRunning=true', () => {
    setFormRunningState(true);
    expect(document.getElementById('manual-abort-download-button').disabled).toBe(false);
  });

  it('re-enables all config fields when isRunning=false', () => {
    setFormRunningState(true);
    setFormRunningState(false);
    for (const id of configFieldIds) {
      expect(document.getElementById(id).disabled, `${id} should be enabled`).toBe(false);
    }
  });

  it('disables abort button when isRunning=false', () => {
    setFormRunningState(true);
    setFormRunningState(false);
    expect(document.getElementById('manual-abort-download-button').disabled).toBe(true);
  });

  it('adds artists-chips-field--disabled class when isRunning=true', () => {
    setFormRunningState(true);
    expect(
      document.getElementById('manual-artists-chips').classList.contains('artists-chips-field--disabled'),
    ).toBe(true);
  });

  it('removes artists-chips-field--disabled class when isRunning=false', () => {
    setFormRunningState(true);
    setFormRunningState(false);
    expect(
      document.getElementById('manual-artists-chips').classList.contains('artists-chips-field--disabled'),
    ).toBe(false);
  });

  it('does not throw when abort button element is absent', () => {
    document.getElementById('manual-abort-download-button').remove();
    expect(() => setFormRunningState(true)).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// Start download button interactions
// ---------------------------------------------------------------------------

describe('start download button', () => {
  it('shows error in panel-b-error when title is missing', () => {
    addArtist('Artist');
    document.getElementById('manual-output-dir-input').value = '/music';
    document.getElementById('manual-start-download-button').click();
    const errorEl = document.getElementById('manual-panel-b-error');
    expect(errorEl.classList.contains('is-hidden')).toBe(false);
    expect(errorEl.textContent).toBe('Título é obrigatório.');
  });

  it('shows error in panel-b-error when artists list is empty', () => {
    document.getElementById('manual-title-input').value = 'Song';
    document.getElementById('manual-output-dir-input').value = '/music';
    document.getElementById('manual-start-download-button').click();
    const errorEl = document.getElementById('manual-panel-b-error');
    expect(errorEl.classList.contains('is-hidden')).toBe(false);
    expect(errorEl.textContent).toBe('Adicione pelo menos um artista.');
  });

  it('shows error in panel-b-error when output_dir is missing', () => {
    document.getElementById('manual-title-input').value = 'Song';
    addArtist('Artist');
    document.getElementById('manual-start-download-button').click();
    const errorEl = document.getElementById('manual-panel-b-error');
    expect(errorEl.classList.contains('is-hidden')).toBe(false);
    expect(errorEl.textContent).toBe('Selecione um diretório de destino.');
  });

  it('does not call api when validation fails', () => {
    const mock = { manual_start_download: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('manual-start-download-button').click();
    expect(mock.manual_start_download).not.toHaveBeenCalled();
  });

  it('calls api.manual_start_download with correct form data on valid submit', () => {
    const mock = { manual_start_download: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('manual-title-input').value = 'Imagine';
    addArtist('John Lennon');
    document.getElementById('manual-output-dir-input').value = '/music/album';
    document.getElementById('manual-start-download-button').click();

    expect(mock.manual_start_download).toHaveBeenCalledOnce();
    const formData = mock.manual_start_download.mock.calls[0][0];
    expect(formData.title).toBe('Imagine');
    expect(formData.artists).toContain('John Lennon');
    expect(formData.output_dir).toBe('/music/album');
  });

  it('calls setFormRunningState(true) after valid submit', () => {
    window.pywebview = { api: { manual_start_download: vi.fn() } };
    document.getElementById('manual-title-input').value = 'Song';
    addArtist('Artist');
    document.getElementById('manual-output-dir-input').value = '/music';
    document.getElementById('manual-start-download-button').click();

    expect(document.getElementById('manual-start-download-button').disabled).toBe(true);
    expect(document.getElementById('manual-abort-download-button').disabled).toBe(false);
  });

  it('hides panel-b-error before starting download on valid submit', () => {
    // Trigger an error first
    document.getElementById('manual-start-download-button').click();
    expect(document.getElementById('manual-panel-b-error').classList.contains('is-hidden')).toBe(false);

    // Fill valid data and submit
    window.pywebview = { api: { manual_start_download: vi.fn() } };
    document.getElementById('manual-title-input').value = 'Song';
    addArtist('Artist');
    document.getElementById('manual-output-dir-input').value = '/music';
    document.getElementById('manual-start-download-button').click();

    expect(document.getElementById('manual-panel-b-error').classList.contains('is-hidden')).toBe(true);
  });

  it('does not throw when api is not available', () => {
    delete window.pywebview;
    document.getElementById('manual-title-input').value = 'Song';
    addArtist('Artist');
    document.getElementById('manual-output-dir-input').value = '/music';
    expect(() => document.getElementById('manual-start-download-button').click()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// Abort button
// ---------------------------------------------------------------------------

describe('abort button', () => {
  it('calls api.manual_abort when clicked', () => {
    const mock = { manual_abort: vi.fn() };
    window.pywebview = { api: mock };
    setFormRunningState(true); // enable abort button
    document.getElementById('manual-abort-download-button').click();
    expect(mock.manual_abort).toHaveBeenCalledOnce();
  });

  it('does not throw when api is not available', () => {
    delete window.pywebview;
    setFormRunningState(true);
    expect(() => document.getElementById('manual-abort-download-button').click()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// Choose output directory button
// ---------------------------------------------------------------------------

describe('choose output directory button', () => {
  it('fills output-dir-input with the selected path', async () => {
    const mock = { choose_output_dir: vi.fn().mockResolvedValue('/selected/path') };
    window.pywebview = { api: mock };
    document.getElementById('manual-choose-output-dir-button').click();
    await vi.waitUntil(() => document.getElementById('manual-output-dir-input').value !== '');
    expect(document.getElementById('manual-output-dir-input').value).toBe('/selected/path');
  });

  it('does not fill input when choose_output_dir returns null (dialog cancelled)', async () => {
    const mock = { choose_output_dir: vi.fn().mockResolvedValue(null) };
    window.pywebview = { api: mock };
    document.getElementById('manual-choose-output-dir-button').click();
    await new Promise((r) => setTimeout(r, 0));
    expect(document.getElementById('manual-output-dir-input').value).toBe('');
  });

  it('does not throw when api is not available', () => {
    delete window.pywebview;
    expect(() => document.getElementById('manual-choose-output-dir-button').click()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// fillImproveSearchForm
// ---------------------------------------------------------------------------

describe('fillImproveSearchForm', () => {
  it('fills title from payload', () => {
    fillImproveSearchForm({ title: 'Imagine', artists: [] });
    expect(document.getElementById('manual-title-input').value).toBe('Imagine');
  });

  it('fills artists as chips from payload', () => {
    fillImproveSearchForm({ title: 'Hey Jude', artists: ['The Beatles', 'Paul McCartney'] });
    expect(getArtists()).toEqual(['The Beatles', 'Paul McCartney']);
    expect(document.querySelectorAll('.artist-chip')).toHaveLength(2);
  });

  it('clears existing artists before filling new ones', () => {
    addArtist('Old Artist');
    fillImproveSearchForm({ title: 'New Song', artists: ['New Artist'] });
    expect(getArtists()).toEqual(['New Artist']);
  });

  it('disables and unchecks smart-search switch', () => {
    const smartSwitch = document.getElementById('manual-smart-search-switch');
    smartSwitch.checked = true;
    fillImproveSearchForm({ title: 'Song', artists: [] });
    expect(smartSwitch.disabled).toBe(true);
    expect(smartSwitch.checked).toBe(false);
  });

  it('cascades disable to review-search after disabling smart-search', () => {
    fillImproveSearchForm({ title: 'Song', artists: [] });
    expect(document.getElementById('manual-review-search-checkbox').disabled).toBe(true);
  });

  it('handles missing artists key gracefully (no crash, no artists added)', () => {
    fillImproveSearchForm({ title: 'Song Without Artists' });
    expect(getArtists()).toHaveLength(0);
  });

  it('handles empty payload without throwing', () => {
    expect(() => fillImproveSearchForm({})).not.toThrow();
  });

  it('uses empty string for title when payload.title is undefined', () => {
    fillImproveSearchForm({});
    expect(document.getElementById('manual-title-input').value).toBe('');
  });
});

// ---------------------------------------------------------------------------
// playDownloader:improveSearchRequested event
// ---------------------------------------------------------------------------

describe('playDownloader:improveSearchRequested event', () => {
  it('fills the form when event is dispatched', () => {
    document.dispatchEvent(
      new CustomEvent('playDownloader:improveSearchRequested', {
        detail: { title: 'Bohemian Rhapsody', artists: ['Queen'] },
      }),
    );
    expect(document.getElementById('manual-title-input').value).toBe('Bohemian Rhapsody');
    expect(getArtists()).toContain('Queen');
  });

  it('handles event with no detail without throwing', () => {
    expect(() =>
      document.dispatchEvent(
        new CustomEvent('playDownloader:improveSearchRequested'),
      ),
    ).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// playDownloader:collectionFinished event (improve-search context)
// ---------------------------------------------------------------------------

describe('playDownloader:collectionFinished in improve-search context', () => {
  it('calls notify_manual_download_complete when _isImproveSearchContext is true', () => {
    const mock = { notify_manual_download_complete: vi.fn() };
    window.pywebview = { api: mock };

    fillImproveSearchForm({ title: 'Song', artists: ['Artist'] });
    document.dispatchEvent(new CustomEvent('playDownloader:collectionFinished'));

    expect(mock.notify_manual_download_complete).toHaveBeenCalledOnce();
  });

  it('dispatches playDownloaderInternal:improveSearchComplete event', () => {
    window.pywebview = { api: { notify_manual_download_complete: vi.fn() } };
    const handler = vi.fn();
    document.addEventListener('playDownloaderInternal:improveSearchComplete', handler, { once: true });

    fillImproveSearchForm({ title: 'Song', artists: [] });
    document.dispatchEvent(new CustomEvent('playDownloader:collectionFinished'));

    expect(handler).toHaveBeenCalledOnce();
  });

  it('resets _isImproveSearchContext after handling so subsequent events are no-ops', () => {
    window.pywebview = { api: { notify_manual_download_complete: vi.fn() } };
    fillImproveSearchForm({ title: 'Song', artists: [] });
    document.dispatchEvent(new CustomEvent('playDownloader:collectionFinished'));

    // Second event should not trigger another call
    const mock2 = { notify_manual_download_complete: vi.fn() };
    window.pywebview = { api: mock2 };
    document.dispatchEvent(new CustomEvent('playDownloader:collectionFinished'));
    expect(mock2.notify_manual_download_complete).not.toHaveBeenCalled();
  });

  it('does not call notify_manual_download_complete when not in improve-search context', () => {
    const mock = { notify_manual_download_complete: vi.fn() };
    window.pywebview = { api: mock };
    // _isImproveSearchContext is false (no fillImproveSearchForm called)
    document.dispatchEvent(new CustomEvent('playDownloader:collectionFinished'));
    expect(mock.notify_manual_download_complete).not.toHaveBeenCalled();
  });

  it('does not throw when api is not available during improve-search complete', () => {
    delete window.pywebview;
    fillImproveSearchForm({ title: 'Song', artists: [] });
    expect(() =>
      document.dispatchEvent(new CustomEvent('playDownloader:collectionFinished')),
    ).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// window.playDownloaderManualDownload exposure
// ---------------------------------------------------------------------------

describe('window.playDownloaderManualDownload', () => {
  it('exposes setFormRunningState function on window', () => {
    expect(typeof window.playDownloaderManualDownload?.setFormRunningState).toBe('function');
  });

  it('window.playDownloaderManualDownload.setFormRunningState controls abort button state', () => {
    window.playDownloaderManualDownload.setFormRunningState(true);
    expect(document.getElementById('manual-abort-download-button').disabled).toBe(false);
    window.playDownloaderManualDownload.setFormRunningState(false);
    expect(document.getElementById('manual-abort-download-button').disabled).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// getApi
// ---------------------------------------------------------------------------

describe('getApi', () => {
  it('returns null when window.pywebview is not defined', () => {
    delete window.pywebview;
    expect(getApi()).toBeNull();
  });

  it('returns null when window.pywebview.api is undefined', () => {
    window.pywebview = {};
    expect(getApi()).toBeNull();
  });

  it('returns the api object when window.pywebview.api is defined', () => {
    const api = { manual_start_download: vi.fn() };
    window.pywebview = { api };
    expect(getApi()).toBe(api);
  });
});
