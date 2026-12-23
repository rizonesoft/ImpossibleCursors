/* Copy buttons, on the page of an icon and in the panel. */
async function file(address) {
  const answer = await fetch(address);
  if (!answer.ok) throw new Error(`${address} answers ${answer.status}`);
  return answer.text();
}
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-copy]');
  if (!b || 'done' in b.dataset) return;     // it still says Copied
  b.dataset.done = '';
  const said = b.getAttribute('aria-label');
  try {
    const from = b.dataset.copy;
    await navigator.clipboard.writeText(from.startsWith('/') ? await file(from) : from);
    b.setAttribute('aria-label', 'Copied');
    if (b.classList.contains('btn')) { const was = b.textContent; b.textContent = 'Copied'; setTimeout(() => b.textContent = was, 1500); }
  } catch { b.setAttribute('aria-label', 'Not copied: the browser refuses it'); }
  setTimeout(() => { said === null ? b.removeAttribute('aria-label') : b.setAttribute('aria-label', said); delete b.dataset.done; }, 1500);
});
