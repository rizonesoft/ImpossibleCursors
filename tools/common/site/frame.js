/* What every page has: the menu of a small screen and the choice of light or dark, kept for all sites of this address. */
{     // its names stay in here: the scripts of a website stand beside it in one room
  const root = document.documentElement, menu = document.getElementById('menu'), tools = document.getElementById('tools');
  const night = () => root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme:dark)').matches;
  const show = open => { tools.classList.toggle('open', open); menu.setAttribute('aria-expanded', open); };
  menu.addEventListener('click', () => show(!tools.classList.contains('open')));
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && tools.classList.contains('open')) { show(false); menu.focus(); } });
  document.getElementById('theme').addEventListener('click', () => {
    root.dataset.theme = night() ? 'light' : 'dark';
    try { localStorage.setItem('im-theme', root.dataset.theme); } catch {}
    document.dispatchEvent(new CustomEvent('im-theme', {detail: root.dataset.theme}));
  });
}
