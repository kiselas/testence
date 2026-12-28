// Append to the loopback form only. Record no text, selectors or network payloads.
(() => {
  const start = performance.now(), frames = [], timer = [];
  let down, done = false;
  function paint() {
    if (done) return;
    frames.push(performance.now());
    if (frames.length < 1000) requestAnimationFrame(paint);
  }
  requestAnimationFrame(paint);
  const handle = setInterval(() => timer.push(performance.now()), 10);
  document.addEventListener("pointerdown", event => {
    if (event.isTrusted && event.target === document.querySelector("button"))
      down = performance.now();
  }, {capture:true, once:true});
  document.addEventListener("click", event => {
    const click = performance.now();
    done = true;
    clearInterval(handle);
    console.debug("__LAB44_FRAMES__", JSON.stringify({
      trusted: event.isTrusted && event.target === document.querySelector("button"),
      visible: document.visibilityState === "visible", down, click,
      ticks: [start, frames.length, ...frames, ...timer]
    }));
  }, {capture:true, once:true});
})();
