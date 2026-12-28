"""Private latency samples for NextDish's dashboard menu. Never export resource names."""

from collections import Counter
from urllib.parse import urlsplit

# Local equality ordinals are discarded when the document is replaced.
SAMPLE = r"""() => {
  const aliases = new Map();
  const records = [];
  const labels = new Map([
    ["/api/users/me","me"],
    ["/api/me/subscription","subscription"],
    ["/api/admin/establishments","admin-list"],
    ["/api/users/me/establishments","mine"],
    ["/api/admin/dashboard/stats","stats"],
    ["/api/admin/instance-config","instance"]
  ]);
  const resources = performance.getEntriesByType("resource");
  for (const entry of resources) {
    const url = new URL(entry.name);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) continue;
    if (!aliases.has(entry.name)) aliases.set(entry.name,aliases.size);
    const group = labels.get(url.pathname) ??
        (/^\/api\/admin\/establishments\/\d+\/features$/.test(url.pathname) ? "features" :
         url.pathname.startsWith("/api/banquets/") ? "banquets" : "other");
    records.push([aliases.get(entry.name),group,entry.responseStatus,entry.startTime,
      entry.requestStart,entry.responseStart,entry.responseEnd]);
  }
  return {resources:resources.length, records, click:window.__s8291.event,
          mount:window.__s8291.mount, now:performance.now()};
}"""


def measure(page, origin, action):
    methods = Counter()

    def started(request):
        url = urlsplit(request.url)
        if url.scheme + "://" + url.netloc == origin and url.path.startswith("/api/"):
            methods[request.method if request.method in ("GET", "POST") else "other"] += 1

    page.on("request", started)
    try:
        row = action()
        data = page.evaluate(SAMPLE)
        assert data["click"] == row["event"] and data["mount"] == row["mount"]
        assert data["resources"] < 2000
        data["methods"] = dict(methods)
        row["network"] = data
        return row
    finally:
        page.remove_listener("request", started)
