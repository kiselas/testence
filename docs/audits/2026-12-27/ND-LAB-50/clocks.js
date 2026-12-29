// Run inside the catalog's own document. No DOM reads on the sampling path.
const sample = (() => {
    const frames = [], timers = [];
    let interval, raf, hidden = 0, busyStart = 0, busyEnd = 0;
    function frame() {
        frames.push(performance.now());
        raf = requestAnimationFrame(frame);
    }
    function begin() {
        hidden += Number(document.hidden);
        interval = setInterval(() => timers.push(performance.now()), 8);
        raf = requestAnimationFrame(frame);
        if (CALIBRATE) {
            busyStart = performance.now();
            while (performance.now() - busyStart < 100) {}
            busyEnd = performance.now();
        }
    }
    if (MONITOR) {
        document.addEventListener("visibilitychange", () => { hidden++; });
        // The form's own listener sets start before this handler runs.
        input.addEventListener("input", begin, {once:true});
    }
    return dish => {
        if (dish !== 12 || !MONITOR) return [];
        clearInterval(interval);
        cancelAnimationFrame(raf);
        return [hidden, busyStart, busyEnd, frames.length, ...frames,
                timers.length, ...timers];
    };
})();
