// Opt-in local diagnostics. No listeners on data, no I/O while Chromium closes.
export function monitor(child, now) {
  const row = {
    spawn: now(),
    exit: null,
    close: null,
    streams: [null, null, null, null],
    ticks: 0,
    maxGap: 0,
  };
  if (child.stdio.length !== 5) throw Error("Unexpected stdio");
  for (let fd = 1; fd <= 4; fd++) {
    // Node's internal close listener can fire the enclosing child close.
    child.stdio[fd].prependOnceListener("close", () => { row.streams[fd - 1] = now(); });
  }
  let previous;
  let timer;
  function sample(t) {
    row.maxGap = Math.max(row.maxGap, t - previous);
    previous = t;
  }
  child.prependOnceListener("exit", () => {
    row.exit = previous = now();
    timer = setInterval(() => {
      sample(now());
      row.ticks++;
    }, 20);
    timer.unref();
  });
  child.prependOnceListener("close", () => {
    row.close = now();
    clearInterval(timer);
    sample(row.close);
  });
  return row;
}

export function inspect(row) {
  const { spawn, exit, close, streams, ticks, maxGap } = row;
  const span = close - exit;
  if (streams.length !== 4 ||
      ![spawn, exit, close, ...streams, ticks, maxGap].every(t => Number.isSafeInteger(t) && t >= 0) ||
      spawn > exit || exit > close || streams.some(t => t < spawn || t > close) ||
      maxGap > span || maxGap * (ticks + 1) < span)
    throw Error("Incomplete channel timing");
  const afterExit = streams.map(t => t - exit);
  const names = ["stdout", "stderr", "cdpWrite", "cdpRead"];
  const last = Math.max(...afterExit);
  const late = span >= 200e6;
  const pending = names.filter((_, i) => afterExit[i] >= span - 20e6 && afterExit[i] > 0);
  // A stall or descheduling can make every channel look late. Never guess.
  let signal = "short";
  if (late) {
    signal = maxGap >= span / 2 ? "clock-gap" :
      maxGap <= 100e6 && ticks >= 3 && pending.length === 1 ? pending[0] : "unresolved";
  }
  return { signal, span, afterExit, finalGap: span - last, ticks, maxGap };
}
