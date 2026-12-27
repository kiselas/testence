// Synthetic page only. No instrumentation inside the selector or the application.
({name, kind, delay, frames}) => {
  const button = document.querySelector("button");
  const box = document.querySelector("section");
  const read = () => [...box.querySelectorAll("p")].map(node => {
    const rect = node.getBoundingClientRect();
    const style = getComputedStyle(node);
    if (!rect.width || !rect.height || rect.top < 0 || rect.bottom > innerHeight ||
        rect.left < 0 || rect.right > innerWidth || style.visibility !== "visible" ||
        style.opacity !== "1" || document.visibilityState !== "visible") return null;
    return node.innerText;
  });
  const mark = {name, kind, delay, clicks: 0, samples: [], initial: read()};
  window.pulse = mark;
  button.addEventListener("click", event => {
    mark.clicks++;
    if (mark.clicks !== 1 || !event.isTrusted) return;
    mark.trusted = event.isTrusted;
    mark.click = performance.now();
    setTimeout(() => requestAnimationFrame(function show() {
      mark.open = performance.now();
      box.innerHTML = kind === "duplicate" ? "<p>Ready</p><p>Ready</p>" : "<p>Ready</p>";
      function sample() {
        mark.samples.push([performance.now(), read()]);
        requestAnimationFrame(() => {
          if (mark.samples.length < frames) return sample();
          box.innerHTML = kind === "duplicate" ? "<p>Ready</p>" : "<p>Old</p>";
          mark.close = performance.now();
          mark.final = read();
        });
      }
      sample();
    }), delay);
  });
}
