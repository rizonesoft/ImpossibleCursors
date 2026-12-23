/* What every page has: the menu of a small screen and the choice of light or dark, kept for all sites of this address. */
const root = document.documentElement, menu = document.getElementById('menu'), tools = document.getElementById('tools');
const night = () => root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme:dark)').matches;
menu.addEventListener('click', () => menu.setAttribute('aria-expanded', tools.classList.toggle('open')));
document.getElementById('theme').addEventListener('click', () => {
  root.dataset.theme = night() ? 'light' : 'dark';
  try { localStorage.setItem('im-theme', root.dataset.theme); } catch {}
  document.dispatchEvent(new CustomEvent('im-theme', {detail: root.dataset.theme}));
});
