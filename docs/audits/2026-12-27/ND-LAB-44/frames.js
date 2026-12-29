/* Synthetic fixture only. No extra reads of product state or injected input. */
(() => {
  const ticks = [];
  let input, down;
  const mark = () => performance.now();
  function observe() {
    ticks.push(mark() - input);
    if (down === undefined && ticks.length < 120)
      requestAnimationFrame(observe);
  }
  document.addEventListener("input", () => {
    input = mark();
    if (OBSERVE) requestAnimationFrame(observe);
  }, {once:true, capture:true});
  document.addEventListener("pointerdown", () => {
    down = mark() - input;
  }, {once:true, capture:true});
  document.addEventListener("click", event => {
    console.debug("__LAB44_FRAMES__", JSON.stringify({
      trusted: event.isTrusted, visible: document.visibilityState === "visible",
      down, click: mark()-input, ticks
    }));
  }, {once:true, capture:true});
})();
