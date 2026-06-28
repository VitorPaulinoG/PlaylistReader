/**
 * tabs.js
 *
 * Modulo independente (DA-12: JS puro/ES Modules nativos, sem bundler) que
 * implementa a navegacao entre as 3 abas do shell (painel A): Download
 * Automatizado, Download Manual e Revisar Playlist (AC-08).
 *
 * Comportamento:
 *   - cada botao de aba (`.tab-nav__tab[data-tab]`) recebe um listener de
 *     clique que ativa a secao de conteudo correspondente
 *     (`.tab-panel[data-tab-panel]` com o mesmo valor) e oculta as demais -
 *     nunca duas secoes visiveis simultaneamente;
 *   - o estado visual do botao ativo e refletido via classe
 *     `tab-nav__tab--active` + `aria-selected="true"` (os demais botoes
 *     recebem `aria-selected="false"`); a secao ativa recebe a classe
 *     `tab-panel--active` e tem o atributo `hidden` removido, enquanto as
 *     demais ganham `hidden` de volta (espelha o estado inicial já definido
 *     em `index.html`/`shell.css` para a aba Download Automatizado, sem
 *     depender de JS no primeiro carregamento - ver task-017);
 *   - este modulo NUNCA chama `pywebview.api` - navegacao entre abas e
 *     puramente client-side, sem nenhuma dependencia do Backend.
 */

const TAB_BUTTON_SELECTOR = ".tab-nav__tab[data-tab]";

function getTabButtons() {
  return Array.from(document.querySelectorAll(TAB_BUTTON_SELECTOR));
}

function getTabPanel(tabName) {
  return document.querySelector(`.tab-panel[data-tab-panel="${tabName}"]`);
}

/** Ativa a aba `tabName`, ocultando as demais abas e seus paineis. */
function activateTab(tabName) {
  getTabButtons().forEach((button) => {
    const isActive = button.dataset.tab === tabName;
    button.classList.toggle("tab-nav__tab--active", isActive);
    button.setAttribute("aria-selected", String(isActive));
  });

  document.querySelectorAll(".tab-panel[data-tab-panel]").forEach((panel) => {
    const isActive = panel.dataset.tabPanel === tabName;
    panel.classList.toggle("tab-panel--active", isActive);
    panel.hidden = !isActive;
  });
}

function initTabs() {
  getTabButtons().forEach((button) => {
    button.addEventListener("click", () => {
      const tabName = button.dataset.tab;
      if (tabName && getTabPanel(tabName)) {
        activateTab(tabName);
      }
    });
  });
}

document.addEventListener("DOMContentLoaded", initTabs);
