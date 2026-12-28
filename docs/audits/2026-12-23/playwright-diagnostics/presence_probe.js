// Injected only in the isolated manager page. No payloads leave this closure.
({ origin, names, trial }) => {
  if (location.origin !== origin || window !== window.top) return;
  const rows = [];
  function mark(kind, stage) {
    rows.push([kind, stage, performance.now()]);
  }
  const guestStage = contains => contains(names[0]) ? (contains(names[1]) ? 2 : 1) : 0;
  let previous = 0;
  let release;
  let blocked = false;
  function observe() {
    const lines = [...document.querySelectorAll(".banquet-event-copy p")];
    const visible = lines.filter(el =>
      el.checkVisibility({ visibilityProperty: true }) && el.getBoundingClientRect().height > 0
    );
    const stage = Math.max(0, ...visible.map(el => guestStage(n => el.textContent.includes(n))));
    if (stage !== previous) {
      previous = stage;
      mark("visible", stage);
    }
  }
  const observer = new MutationObserver(observe);
  observer.observe(document, { childList: true, subtree: true, characterData: true, attributes: true });
  const Native = window.WebSocket;
  window.WebSocket = new Proxy(Native, {
    construct(target, args, receiver) {
      const socket = Reflect.construct(target, args, receiver);
      if (!new URL(socket.url).pathname.startsWith("/ws/banquets/")) return socket;
      socket.addEventListener("message", event => {
        const data = JSON.parse(event.data);
        if (data.type !== "heartbeat" && data.type !== "session.ready") return;
        const stage = guestStage(name => data.participants?.some(p => p.display_name === name));
        mark(data.type, stage);
        if (trial === "drop" && stage === 2) {
          mark("dropped", 2);
          event.stopImmediatePropagation();
        }
      }, { capture: true });
      return socket;
    }
  });
  window.__s8296 = {
    begin(stage) {
      // Only a negative control hides the row until after the unchanged 10 s budget.
      if (stage === 2 && trial === "late") {
        const style = document.createElement("style");
        style.textContent = ".banquet-event-copy p {visibility:hidden!important}";
        document.head.append(style);
        blocked = true;
        mark("blocked", 2);
        release = new Promise(resolve => setTimeout(() => {
          style.remove();
          blocked = false;
          mark("released", 2);
          observe();
          resolve();
        }, 10400));
      }
      mark("begin", stage);
    },
    async end([stage, ok]) {
      mark(ok ? "passed" : "failed", stage);
      if (blocked) await release;
      if (stage === 2) observer.disconnect();
      return rows;
    }
  };
}
