// Private stand. No URL, product text or input value leaves the page.
(() => {
  if (self !== top || location.origin !== 'http://127.0.0.1:15166' ||
      location.pathname !== '/dashboard') return;
  const selector = 'section.banquet-panel > .banquet-row > button';
  const ready = new Map();
  const entries = [];
  function record(batch) {
    for (const entry of batch) {
      if (entry.startTime < opened || (hit !== undefined && entry.startTime > hit) ||
          !['fetch', 'xmlhttprequest'].includes(entry.initiatorType)) continue;
      const url = new URL(entry.name);
      if (url.origin === location.origin &&
          /^\/api\/banquets\/establishments\/\d+\/catalog$/.test(url.pathname)) {
        entries.push([entry.startTime, entry.responseEnd, entry.responseStatus]);
      }
    }
  }
  const resources = new PerformanceObserver(list => record(list.getEntries()));
  const controller = new AbortController();
  const options = {capture: true, signal: controller.signal};
  let opened, input, panel, down, pressed, hit, dom, invalid = false;

  function candidate(el) {
    return el.matches(selector) && el.textContent.trim() === 'В шаблон' &&
      el.parentElement.querySelector('.banquet-source') && !el.matches(':disabled');
  }

  function sample(records) {
    if (!panel?.isConnected) {
      ready.clear();
      panel = [...document.querySelectorAll('section.banquet-panel')].find(
        p => p.querySelector(':scope > h2')?.textContent.trim() === 'Новый шаблон'
      );
      if (!panel) return;
    } else if (!records.some(r => panel.contains(r.target) ||
        [...r.removedNodes].some(n => n.contains(panel)))) return;
    // Drop a detached or disabled node, including a same-batch reinsertion.
    for (const [el] of ready) {
      if (!panel.contains(el) || !candidate(el) || records.some(r =>
        (r.attributeName === 'disabled' && r.target === el) ||
        [...r.removedNodes].some(n => n.contains(el)))) ready.delete(el);
    }
    for (const el of panel.querySelectorAll(selector)) {
      if (!ready.has(el) && candidate(el)) ready.set(el, performance.now());
    }
  }
  const observer = new MutationObserver(sample);

  document.addEventListener('input', e => {
    if (opened === undefined || !e.target.matches?.('label > input') ||
        e.target.parentElement.textContent.trim() !== 'Название шаблона') return;
    if (!e.isTrusted || input !== undefined || !panel?.contains(e.target)) invalid = true;
    input = performance.now();
  }, options);

  document.addEventListener('pointerdown', e => {
    const el = e.target.closest?.(selector);
    if (!el || opened === undefined) return;
    if (!e.isTrusted || pressed || !panel?.contains(el) || !ready.has(el)) invalid = true;
    down = performance.now();
    pressed = el;
    dom = ready.get(el);
  }, options);

  document.addEventListener('click', e => {
    const el = e.target.closest?.('button');
    if (!el) return;
    if (el.textContent.trim() === 'Новый шаблон') {
      if (!e.isTrusted || opened !== undefined || document.querySelector(selector)) invalid = true;
      opened = performance.now();
      resources.observe({type: 'resource'});
      observer.observe(document, {subtree: true, childList: true, characterData: true,
        attributes: true, attributeFilter: ['class', 'disabled']});
      return;
    }
    if (opened === undefined || !el.matches(selector)) return;
    hit = performance.now();
    if (!e.isTrusted || el !== pressed || !candidate(el) || !panel?.contains(el) ||
        ready.get(el) !== dom) invalid = true;
    controller.abort();
    observer.disconnect();
    ready.clear();
  }, options);

  window.__testenceCatalog422 = () => {
    delete window.__testenceCatalog422;
    controller.abort();
    observer.disconnect();
    record(resources.takeRecords());
    resources.disconnect();
    if (invalid || hit === undefined || dom === undefined) return null;
    if (entries.length !== 1 || entries[0][2] !== 200) return null;
    return [opened, entries[0][0], entries[0][1], dom, input, down, hit];
  };
})();
