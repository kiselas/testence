// Private pairedcss stand only. Read-only DOM observations, never a UI oracle.
(() => {
  if (self !== top) return;
  const heading = location.origin === 'http://127.0.0.1:15158' && location.pathname === '/login';
  const menu = location.origin === 'http://127.0.0.1:15166' && location.pathname === '/dashboard';
  if (!heading && !menu) return;
  const selector = 'a[href="/banquets"]';
  let begin = heading ? null : 0;
  let first = null, node = null, hit = null, count = 0, invalid = false;
  let frame, expire;
  const observer = new MutationObserver(sample);
  function checkRemoved(records) {
    for (const record of records) {
      for (const child of record.removedNodes) {
        if (child === node || child.contains(node)) invalid = true;
      }
    }
  }
  const removed = new MutationObserver(checkRemoved);

  function find() {
    const matches = heading
      ? [...document.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading]')]
          .filter(el => el.textContent.trim() === 'Аналитика')
      : [...document.querySelectorAll(selector)];
    if (matches.length > 1) invalid = true;
    const el = matches[0];
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    if (!rect.width || !rect.height || style.visibility !== 'visible') return null;
    if (menu && (style.pointerEvents === 'none' || el.closest('[aria-disabled=true],[inert]'))) {
      return null;
    }
    return el;
  }

  function sample() {
    if (node) return;
    const current = find();
    if (current) {
      node = current;
      first = performance.now();
      observer.disconnect();
      cancelAnimationFrame(frame);
      // Detect removal even if the same node is reinserted before the final read.
      // No more layout reads until the trusted click or the heading receipt.
      removed.observe(document, {subtree:true, childList:true});
    }
  }

  function tick() {
    sample();
    if (!node) frame = requestAnimationFrame(tick);
  }

  function stop() {
    observer.disconnect();
    removed.disconnect();
    cancelAnimationFrame(frame);
    clearTimeout(expire);
  }

  function start() {
    expire = setTimeout(() => {
      invalid = true;
      stop();
      document.removeEventListener('click', click, true);
    }, 30000);
    observer.observe(document, {subtree:true, childList:true, characterData:true});
    tick();
  }

  function click(event) {
    const el = event.target?.closest?.(heading ? 'button' : selector);
    if (!el || (heading && el.textContent.trim() !== 'Войти')) return;
    if (!event.isTrusted || ++count !== 1) {
      invalid = true;
      return;
    }
    if (heading) {
      begin = performance.now();
      if (find()) invalid = true; // reject an already visible heading
      start();
    } else {
      hit = performance.now();
      checkRemoved(removed.takeRecords());
      if (!node || el !== node || find() !== node) invalid = true;
      removed.disconnect();
    }
  }

  document.addEventListener('click', click, {capture:true, passive:true});
  if (menu) start();
  Object.defineProperty(window, '__testenceDashboard371', {
    configurable: true,
    value: () => {
      const read = performance.now();
      checkRemoved(removed.takeRecords());
      if (heading && (!node || find() !== node)) invalid = true;
      stop();
      document.removeEventListener('click', click, true);
      delete window.__testenceDashboard371;
      if (invalid || count !== 1 || first === null || begin === null) return null;
      return [heading ? 1 : 2, begin, first, heading ? read : hit, read, count];
    }
  });
})();
