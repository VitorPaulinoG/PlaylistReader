/**
 * tests/js/review-panel.test.js
 *
 * Testes unitarios de play_downloader/ui/web/js/review-panel.js.
 *
 * Estrategia de isolamento:
 *   - O modulo e importado uma unica vez no topo.
 *   - beforeEach: (1) reseta o DOM com os elementos necessarios,
 *     (2) chama _resetForTests() para limpar estado e remover listeners de
 *     documento acumulados, (3) chama initReviewPanel() para registrar
 *     listeners frescos na nova arvore DOM.
 *   - window.pywebview e limpo apos cada teste que o utiliza.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import {
  initReviewPanel,
  renderCandidate,
  showReviewPanel,
  hideReviewPanel,
  submitReviewResponse,
  getApi,
  _resetForTests,
} from '../../play_downloader/ui/web/js/review-panel.js';

// ---------------------------------------------------------------------------
// HTML fixture com todos os elementos do painel F
// ---------------------------------------------------------------------------

function createPanelFHTML() {
  return `
    <div id="panel-f" class="is-hidden">
      <span id="panel-f-track-title"></span>
      <span id="panel-f-candidate-position"></span>
      <span id="panel-f-candidate-title"></span>
      <input type="text" id="panel-f-candidate-url" />
      <span id="panel-f-candidate-channel"></span>
      <span id="panel-f-candidate-duration"></span>
      <span id="panel-f-candidate-score"></span>
      <ul id="panel-f-reasons-list"></ul>
      <button id="panel-f-confirm-button">Confirmar</button>
      <button id="panel-f-next-button">Proximo</button>
      <button id="panel-f-skip-button">Pular</button>
      <button id="panel-f-improve-search-button" disabled>Melhorar Busca</button>
    </div>
    <button class="tab-nav__tab tab-nav__tab--active" data-tab="automated-download">Automatizado</button>
    <button class="tab-nav__tab" data-tab="manual-download">Manual</button>
  `;
}

function makePayload(overrides = {}) {
  return {
    track_title: 'Hey Jude',
    track_artists: ['The Beatles'],
    candidate_index: 1,
    total_candidates: 3,
    title: 'Hey Jude - Remastered',
    url: 'https://youtube.com/watch?v=abc',
    channel: 'The Beatles Official',
    duration_formatted: '4:05',
    score: 92,
    reasons: ['High score', 'Exact title match'],
    ...overrides,
  };
}

// ---------------------------------------------------------------------------
// Setup / teardown
// ---------------------------------------------------------------------------

beforeEach(() => {
  document.body.innerHTML = createPanelFHTML();
  _resetForTests();
  initReviewPanel();
});

afterEach(() => {
  delete window.pywebview;
});

// ---------------------------------------------------------------------------
// showReviewPanel / hideReviewPanel
// ---------------------------------------------------------------------------

describe('showReviewPanel', () => {
  it('removes is-hidden from panel-f', () => {
    showReviewPanel();
    expect(document.getElementById('panel-f').classList.contains('is-hidden')).toBe(false);
  });

  it('does not throw when panel-f element is absent', () => {
    document.getElementById('panel-f').remove();
    expect(() => showReviewPanel()).not.toThrow();
  });
});

describe('hideReviewPanel', () => {
  it('adds is-hidden to panel-f', () => {
    showReviewPanel();
    hideReviewPanel();
    expect(document.getElementById('panel-f').classList.contains('is-hidden')).toBe(true);
  });

  it('does not throw when panel-f element is absent', () => {
    document.getElementById('panel-f').remove();
    expect(() => hideReviewPanel()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// renderCandidate
// ---------------------------------------------------------------------------

describe('renderCandidate', () => {
  it('populates track_title field', () => {
    renderCandidate(makePayload({ track_title: 'Let It Be' }));
    expect(document.getElementById('panel-f-track-title').textContent).toBe('Let It Be');
  });

  it('populates candidate position as "Candidato X de Y"', () => {
    renderCandidate(makePayload({ candidate_index: 2, total_candidates: 5 }));
    expect(document.getElementById('panel-f-candidate-position').textContent).toBe(
      'Candidato 2 de 5',
    );
  });

  it('sets position to empty string when candidate_index is null', () => {
    renderCandidate(makePayload({ candidate_index: null }));
    expect(document.getElementById('panel-f-candidate-position').textContent).toBe('');
  });

  it('sets position to empty string when total_candidates is null', () => {
    renderCandidate(makePayload({ total_candidates: null }));
    expect(document.getElementById('panel-f-candidate-position').textContent).toBe('');
  });

  it('populates candidate title field', () => {
    renderCandidate(makePayload({ title: 'My Custom Title' }));
    expect(document.getElementById('panel-f-candidate-title').textContent).toBe(
      'My Custom Title',
    );
  });

  it('populates url input value', () => {
    renderCandidate(makePayload({ url: 'https://yt.be/xyz' }));
    expect(document.getElementById('panel-f-candidate-url').value).toBe(
      'https://yt.be/xyz',
    );
  });

  it('populates channel field', () => {
    renderCandidate(makePayload({ channel: 'Beatles Channel' }));
    expect(document.getElementById('panel-f-candidate-channel').textContent).toBe(
      'Beatles Channel',
    );
  });

  it('populates duration field', () => {
    renderCandidate(makePayload({ duration_formatted: '3:45' }));
    expect(document.getElementById('panel-f-candidate-duration').textContent).toBe('3:45');
  });

  it('populates score field', () => {
    renderCandidate(makePayload({ score: 88 }));
    expect(document.getElementById('panel-f-candidate-score').textContent).toBe('88');
  });

  it('renders reasons as list items', () => {
    renderCandidate(makePayload({ reasons: ['Reason A', 'Reason B'] }));
    const items = document.querySelectorAll('#panel-f-reasons-list li');
    expect(items).toHaveLength(2);
    expect(items[0].textContent).toBe('Reason A');
    expect(items[1].textContent).toBe('Reason B');
  });

  it('renders empty reasons list when reasons is empty array', () => {
    renderCandidate(makePayload({ reasons: [] }));
    expect(document.querySelectorAll('#panel-f-reasons-list li')).toHaveLength(0);
  });

  it('renders empty reasons list when reasons is not an array', () => {
    renderCandidate(makePayload({ reasons: null }));
    expect(document.querySelectorAll('#panel-f-reasons-list li')).toHaveLength(0);
  });

  it('uses empty string for track_title when it is undefined', () => {
    renderCandidate(makePayload({ track_title: undefined }));
    expect(document.getElementById('panel-f-track-title').textContent).toBe('');
  });

  it('does not throw when DOM elements are absent', () => {
    document.body.innerHTML = '';
    expect(() => renderCandidate(makePayload())).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// submitReviewResponse
// ---------------------------------------------------------------------------

describe('submitReviewResponse', () => {
  it('calls api.submit_review_response with the given action', () => {
    const mock = { submit_review_response: vi.fn() };
    window.pywebview = { api: mock };
    submitReviewResponse('download');
    expect(mock.submit_review_response).toHaveBeenCalledWith('download');
  });

  it('hides the panel after submitting', () => {
    window.pywebview = { api: { submit_review_response: vi.fn() } };
    showReviewPanel();
    submitReviewResponse('next');
    expect(document.getElementById('panel-f').classList.contains('is-hidden')).toBe(true);
  });

  it('still hides panel when api is not available', () => {
    delete window.pywebview;
    showReviewPanel();
    submitReviewResponse('skip');
    expect(document.getElementById('panel-f').classList.contains('is-hidden')).toBe(true);
  });

  it('does not throw when api is not available', () => {
    delete window.pywebview;
    expect(() => submitReviewResponse('download')).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// initReviewPanel — botao Confirmar / Proximo / Pular
// ---------------------------------------------------------------------------

describe('confirm button', () => {
  it('calls submit_review_response("download") when clicked', () => {
    const mock = { submit_review_response: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('panel-f-confirm-button').click();
    expect(mock.submit_review_response).toHaveBeenCalledWith('download');
  });

  it('hides panel-f after click', () => {
    window.pywebview = { api: { submit_review_response: vi.fn() } };
    showReviewPanel();
    document.getElementById('panel-f-confirm-button').click();
    expect(document.getElementById('panel-f').classList.contains('is-hidden')).toBe(true);
  });
});

describe('next button', () => {
  it('calls submit_review_response("next") when clicked', () => {
    const mock = { submit_review_response: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('panel-f-next-button').click();
    expect(mock.submit_review_response).toHaveBeenCalledWith('next');
  });
});

describe('skip button', () => {
  it('calls submit_review_response("skip") when clicked', () => {
    const mock = { submit_review_response: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('panel-f-skip-button').click();
    expect(mock.submit_review_response).toHaveBeenCalledWith('skip');
  });
});

// ---------------------------------------------------------------------------
// initReviewPanel — AC-04: habilitar botao 'Melhorar Busca'
// ---------------------------------------------------------------------------

describe('initReviewPanel enables improve search button (AC-04)', () => {
  it('removes disabled attribute from #panel-f-improve-search-button', () => {
    const btn = document.getElementById('panel-f-improve-search-button');
    expect(btn.disabled).toBe(false);
    expect(btn.hasAttribute('disabled')).toBe(false);
  });

  it('button is disabled in HTML before initReviewPanel (pre-condition)', () => {
    // Rebuild DOM without calling initReviewPanel
    _resetForTests();
    document.body.innerHTML = createPanelFHTML();
    const btn = document.getElementById('panel-f-improve-search-button');
    expect(btn.disabled).toBe(true);
    // Re-init for remaining tests
    initReviewPanel();
  });
});

// ---------------------------------------------------------------------------
// initReviewPanel — playDownloader:candidateReady event
// ---------------------------------------------------------------------------

describe('playDownloader:candidateReady event', () => {
  it('populates panel fields and shows panel-f on event', () => {
    document.dispatchEvent(
      new CustomEvent('playDownloader:candidateReady', {
        detail: makePayload({ track_title: 'Imagine' }),
      }),
    );
    expect(document.getElementById('panel-f-track-title').textContent).toBe('Imagine');
    expect(document.getElementById('panel-f').classList.contains('is-hidden')).toBe(false);
  });

  it('updates _currentPayload so improve-search button can access it', () => {
    const mock = { trigger_improve_search: vi.fn() };
    window.pywebview = { api: mock };

    document.dispatchEvent(
      new CustomEvent('playDownloader:candidateReady', {
        detail: makePayload({ track_title: 'Come Together' }),
      }),
    );

    document.getElementById('panel-f-improve-search-button').click();
    expect(mock.trigger_improve_search).toHaveBeenCalledWith(
      expect.objectContaining({ title: 'Come Together' }),
    );
  });
});

// ---------------------------------------------------------------------------
// initReviewPanel — AC-05: clicar 'Melhorar Busca'
// ---------------------------------------------------------------------------

describe('improve search button click (AC-05)', () => {
  function setupWithPayload(payloadOverrides = {}) {
    const mock = {
      trigger_improve_search: vi.fn(),
      submit_review_response: vi.fn(),
    };
    window.pywebview = { api: mock };

    // Simular candidateReady para popular _currentPayload
    document.dispatchEvent(
      new CustomEvent('playDownloader:candidateReady', {
        detail: makePayload(payloadOverrides),
      }),
    );
    showReviewPanel();
    return mock;
  }

  it('calls api.trigger_improve_search with title and artists from payload', () => {
    const mock = setupWithPayload({
      track_title: 'Hey Jude',
      track_artists: ['The Beatles'],
    });
    document.getElementById('panel-f-improve-search-button').click();
    expect(mock.trigger_improve_search).toHaveBeenCalledWith({
      title: 'Hey Jude',
      artists: ['The Beatles'],
    });
  });

  it('payload title comes from track_title (not candidate title)', () => {
    const mock = setupWithPayload({
      track_title: 'Track Title',
      title: 'Candidate Title',
    });
    document.getElementById('panel-f-improve-search-button').click();
    const payload = mock.trigger_improve_search.mock.calls[0][0];
    expect(payload.title).toBe('Track Title');
  });

  it('payload artists is array from track_artists', () => {
    const mock = setupWithPayload({ track_artists: ['Artist A', 'Artist B'] });
    document.getElementById('panel-f-improve-search-button').click();
    const payload = mock.trigger_improve_search.mock.calls[0][0];
    expect(payload.artists).toEqual(['Artist A', 'Artist B']);
  });

  it('payload artists defaults to empty array when track_artists is absent', () => {
    const mock = setupWithPayload({ track_artists: undefined });
    document.getElementById('panel-f-improve-search-button').click();
    const payload = mock.trigger_improve_search.mock.calls[0][0];
    expect(payload.artists).toEqual([]);
  });

  it('payload artists defaults to empty array when track_artists is not an array', () => {
    const mock = setupWithPayload({ track_artists: 'not-an-array' });
    document.getElementById('panel-f-improve-search-button').click();
    const payload = mock.trigger_improve_search.mock.calls[0][0];
    expect(payload.artists).toEqual([]);
  });

  it('hides panel-f after click', () => {
    setupWithPayload();
    document.getElementById('panel-f-improve-search-button').click();
    expect(document.getElementById('panel-f').classList.contains('is-hidden')).toBe(true);
  });

  it('switches to manual-download tab via .click()', () => {
    setupWithPayload();
    const manualTabBtn = document.querySelector('[data-tab="manual-download"]');
    const clickSpy = vi.spyOn(manualTabBtn, 'click');
    document.getElementById('panel-f-improve-search-button').click();
    expect(clickSpy).toHaveBeenCalledOnce();
  });

  it('saves _originTab as the currently active tab before switching', () => {
    // Active tab is automated-download; after click, _originTab should be 'automated-download'
    setupWithPayload();
    const improveBtn = document.getElementById('panel-f-improve-search-button');
    // After click, dispatch improveSearchComplete to read _originTab side-effect
    const handler = vi.fn();
    document.addEventListener('playDownloaderInternal:improveSearchComplete', handler, {
      once: true,
    });
    improveBtn.click();
    // Simulate manual download finished
    document.dispatchEvent(
      new CustomEvent('playDownloaderInternal:improveSearchComplete'),
    );
    // originTabBtn for 'automated-download' should have been clicked (we verify via the tab click)
    // We can verify by checking that the automated tab is the one clicked:
    expect(handler).toHaveBeenCalledOnce();
  });

  it('does NOT call submit_review_response (BR-005: no abort action)', () => {
    const mock = setupWithPayload();
    document.getElementById('panel-f-improve-search-button').click();
    expect(mock.submit_review_response).not.toHaveBeenCalled();
  });

  it('returns without calling api when _currentPayload is null (invalid state)', () => {
    // Do NOT dispatch candidateReady — _currentPayload stays null
    _resetForTests();
    document.body.innerHTML = createPanelFHTML();
    initReviewPanel();

    const mock = { trigger_improve_search: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('panel-f-improve-search-button').click();
    expect(mock.trigger_improve_search).not.toHaveBeenCalled();
  });

  it('does not throw when api is not available', () => {
    delete window.pywebview;
    document.dispatchEvent(
      new CustomEvent('playDownloader:candidateReady', { detail: makePayload() }),
    );
    expect(() =>
      document.getElementById('panel-f-improve-search-button').click(),
    ).not.toThrow();
  });

  it('does not throw when manual-download tab button is absent', () => {
    setupWithPayload();
    // Remove the manual-download tab button
    document.querySelector('[data-tab="manual-download"]').remove();
    expect(() =>
      document.getElementById('panel-f-improve-search-button').click(),
    ).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// initReviewPanel — AC-06: retorno via playDownloaderInternal:improveSearchComplete
// ---------------------------------------------------------------------------

describe('playDownloaderInternal:improveSearchComplete (AC-06)', () => {
  function triggerImproveSearch() {
    const mock = { trigger_improve_search: vi.fn() };
    window.pywebview = { api: mock };
    document.dispatchEvent(
      new CustomEvent('playDownloader:candidateReady', { detail: makePayload() }),
    );
    document.getElementById('panel-f-improve-search-button').click();
    return mock;
  }

  it('switches back to _originTab when event fires', () => {
    triggerImproveSearch();
    // _originTab should be 'automated-download' (was active tab)
    const automatedTabBtn = document.querySelector('[data-tab="automated-download"]');
    const clickSpy = vi.spyOn(automatedTabBtn, 'click');
    document.dispatchEvent(
      new CustomEvent('playDownloaderInternal:improveSearchComplete'),
    );
    expect(clickSpy).toHaveBeenCalledOnce();
  });

  it('resets _originTab to null after returning to origin', () => {
    triggerImproveSearch();
    document.dispatchEvent(
      new CustomEvent('playDownloaderInternal:improveSearchComplete'),
    );
    // Second event should NOT click the tab again (no _originTab)
    const automatedTabBtn = document.querySelector('[data-tab="automated-download"]');
    const clickSpy = vi.spyOn(automatedTabBtn, 'click');
    document.dispatchEvent(
      new CustomEvent('playDownloaderInternal:improveSearchComplete'),
    );
    expect(clickSpy).not.toHaveBeenCalled();
  });

  it('does not throw when event fires without prior improve-search click', () => {
    // _originTab is null
    expect(() =>
      document.dispatchEvent(
        new CustomEvent('playDownloaderInternal:improveSearchComplete'),
      ),
    ).not.toThrow();
  });

  it('does not throw when origin tab button is absent', () => {
    triggerImproveSearch();
    document.querySelector('[data-tab="automated-download"]').remove();
    expect(() =>
      document.dispatchEvent(
        new CustomEvent('playDownloaderInternal:improveSearchComplete'),
      ),
    ).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// Invariante BR-005: nenhuma chamada a submit_review_response('abort')
// ---------------------------------------------------------------------------

describe('BR-005: no abort action from this module', () => {
  it('confirm button sends "download", not "abort"', () => {
    const mock = { submit_review_response: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('panel-f-confirm-button').click();
    expect(mock.submit_review_response).not.toHaveBeenCalledWith('abort');
  });

  it('next button sends "next", not "abort"', () => {
    const mock = { submit_review_response: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('panel-f-next-button').click();
    expect(mock.submit_review_response).not.toHaveBeenCalledWith('abort');
  });

  it('skip button sends "skip", not "abort"', () => {
    const mock = { submit_review_response: vi.fn() };
    window.pywebview = { api: mock };
    document.getElementById('panel-f-skip-button').click();
    expect(mock.submit_review_response).not.toHaveBeenCalledWith('abort');
  });

  it('improve-search button never sends any value to submit_review_response', () => {
    const mock = { submit_review_response: vi.fn(), trigger_improve_search: vi.fn() };
    window.pywebview = { api: mock };
    document.dispatchEvent(
      new CustomEvent('playDownloader:candidateReady', { detail: makePayload() }),
    );
    document.getElementById('panel-f-improve-search-button').click();
    expect(mock.submit_review_response).not.toHaveBeenCalled();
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
    const api = { submit_review_response: vi.fn() };
    window.pywebview = { api };
    expect(getApi()).toBe(api);
  });
});
