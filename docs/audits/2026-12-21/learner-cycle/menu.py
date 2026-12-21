"""CORE-282. Serial authoring comparison of a hard visit and the visible employee menu."""

from time import perf_counter
from urllib.parse import urlsplit

from owner import DASHBOARD
from stand.probe_learner import require, run
from stand.probe_resume import ROOT, SEED, Resume, ui


class Entry(Resume):
    modes = ("warm", "A1", "B1", "B2", "A2", "B3", "A3", "A4", "B4")

    def exercise(self, ex, page, _email, events):
        ex.expect_visible(DASHBOARD)
        starts = sum(self.requests.values())
        start = perf_counter()
        if self.mode.startswith("A"):
            ex.goto("/learning", intent="Загрузить новый документ обучения")
            ui.overview_results(ex, SEED)
            require(self.requests["/learning"] == 1, "full visit")
        else:
            ui.overview(ex, SEED)
            require(self.requests["/learning"] == 0, "menu navigation")
        elapsed = perf_counter() - start
        check_ids = [
            e["assertion_id"]
            for e in events
            if e["kind"] == "assertion" and e.get("claim_id") == ui.CLAIM
        ]
        expected = [
            ui.CLAIM + "." + k
            for k in ("today", "name", "half", "deadline", "bar", "date", "continue")
        ]
        require(check_ids == expected, "same seven observations")
        require(urlsplit(page.url).path == "/learning", "route")
        require(
            self.requests[ROOT + "/dashboard"] == self.requests[ROOT + "/enrollments"] == 1,
            "fresh reads",
        )
        print(
            self.mode,
            round(elapsed * 1000, 2),
            "ms",
            sum(self.requests.values()) - starts,
            "non-bundle requests",
        )  # noqa: T201


if __name__ == "__main__":
    run(rebuild=False, scenario=Entry)
