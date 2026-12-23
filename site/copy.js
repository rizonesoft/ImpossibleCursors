/* Copy buttons, on the page of an icon and in the panel. */
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  const said = b.getAttribute('aria-label');
  try {
    const from = b.dataset.copy;
    await navigator.clipboard.writeText(from.startsWith('/') ? await (await fetch(from)).text() : from);
    b.setAttribute('aria-label', 'Copied'); b.dataset.done = '';
    if (b.classList.contains('btn')) { const was = b.textContent; b.textContent = 'Copied'; setTimeout(() => b.textContent = was, 1500); }
  } catch { b.setAttribute('aria-label', 'Not copied: the browser refuses it'); }
  setTimeout(() => { b.setAttribute('aria-label', said); delete b.dataset.done; }, 1500);
});
