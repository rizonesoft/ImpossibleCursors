/* The copy buttons, and on the page of a pointer the way back to the set, the size and the ground that were chosen. */
{
  if (!document.getElementById('stage')) {
    const asked = new URLSearchParams(location.search), made = ['fill', 'rim', 'width', 'look'].some(n => asked.has(n));     // whoever came from /make/ goes back to it
    document.querySelectorAll('.keep,.top a[href="/"]').forEach(a => { if (made && a.pathname === '/') a.pathname = '/make/'; a.search = location.search; });
  }
  const told = Object.assign(document.createElement('p'), {className: 'sr'}); told.setAttribute('role', 'status'); document.body.append(told);
  const tell = (button, text) => { button.dataset.said = told.textContent = text; };
  async function file(address) {
    const answer = await fetch(address);
    if (!answer.ok) throw new Error(`${address} answers ${answer.status}`);
    return answer.text();
  }
  document.addEventListener('click', async e => {
    const b = e.target.closest('[data-copy]');
    if (!b || 'done' in b.dataset) return;     // it still says Copied
    b.dataset.done = '';
    try {
      const from = b.dataset.copy;
      await navigator.clipboard.writeText(from.startsWith('/') ? await file(from) : from);
      tell(b, 'Copied');
    } catch { tell(b, 'Not copied: the browser refuses it'); }
    setTimeout(() => { delete b.dataset.said; delete b.dataset.done; told.textContent = ''; }, 1500);
  });
}
