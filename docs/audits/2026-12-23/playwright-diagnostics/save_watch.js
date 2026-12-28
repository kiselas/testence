(() => {
  'use strict';
  if (window !== window.top || location.origin !== 'http://127.0.0.1:15166' ||
      '__testenceSave523' in window) return;
  let sample = null;
  let observer = null;
  const now = performance.now.bind(performance);
  const stop = () => {
    observer?.disconnect();
    observer = null;
  };
  window.addEventListener('click', event => {
    if (!event.isTrusted || !(event.target instanceof Element)) return;
    const start = now();
    const button = event.target.closest('button.primary[type="submit"]');
    const dialog = button?.closest('dialog.serving-dialog[open]');
    if (!dialog || button.textContent.trim() !== 'Сохранить') return;
    stop();
    sample = null;
    observer = new MutationObserver(() => {
      if (dialog.isConnected && dialog.hasAttribute('open')) return;
      sample = [start, now(), dialog.isConnected ? 1 : 2];
      stop();
    });
    observer.observe(document, {subtree:true, childList:true});
    observer.observe(dialog, {attributes:true, attributeFilter:['open']});
  }, true);
  Object.defineProperty(window, '__testenceSave523', {
    value() {
      const current = sample;
      sample = null;
      stop();
      if (!current) return null;
      const t = now();
      return [t - current[0], t - current[1], current[2]];
    }
  });
})();
