"""One process per synthetic fault, under the same Playwright source and UI contract."""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]


def duplicate(folder):
    run = folder / "duplicate"
    data = json.loads((run / "ci.json").read_bytes())
    assert data["test"]["exit_code"] in (1, 2) and data["final_exit"] != 0
    assert data["quality"]["exit_code"] == 10
    if data["test"]["exit_code"] == 2:
        assert data["run_status"] == "interrupted"
    output = (run / "pytest.log").read_text(encoding="utf-8")
    assert "strict mode violation" in output and "INTERNALERROR" not in output
    receipts = run / "runs" / "session-duplicate"
    tests = 0
    for log in receipts.glob("run-gw*.jsonl"):
        rows = list(map(json.loads, log.read_bytes().splitlines()))
        for start in [e for e in rows if e["kind"] == "test.start"]:
            events = [e for e in rows if e.get("proof_id") == start["proof_id"]]
            (click,) = [e for e in events if e["kind"] == "step.end" and e["step"] == "s4"]
            assert click["status"] == "fail" and click["operation"]["method"] == "click"
            assert not any(e["kind"] in ("assertion", "oracle") for e in events)
            assert not any(e["kind"] == "step.start" and e["step"] == "s5" for e in events)
            assert [e["method"] for e in events if e["kind"] == "api.request"] == [
                "GET",
                "DELETE",
                "GET",
            ]
            tests += 1
    assert tests == 4
    log = (folder / "duplicate.log").read_text(encoding="utf-8-sig")
    requests = json.loads(
        next(s.removeprefix("requests ") for s in log.splitlines() if s.startswith("requests "))
    )
    assert requests == {"POST /login": 4, "GET /form": 4, "GET /state": 8, "DELETE /state": 4}
    print("strict failure", tests, requests)


def binding_check(folder, mode):
    src = folder.parent / "candidate/src"
    sys.path[:0] = [str(src), str(PROJECT), str(HERE.parent / "ND-LAB-73")]
    import binding

    import testence

    # session_scale adds the checkout to sys.path. Pin the selected runner first.
    assert Path(testence.__file__).resolve().parent.parent == src
    from bench import session_scale as bench

    assert Path(bench.evaluate_ci.__code__.co_filename).resolve().is_relative_to(src)

    click = bench.PLAN["x-testence-ui"]["a.visible"]["actions"][1]
    assert click["method"] == "click"
    click["target"] += " within=(css='#checkout')"
    bench.TEST = bench.TEST.replace('name="Save")', 'name="Save",within=Target("css","#checkout"))')
    binding.FORM = binding.FORM.replace(
        "<button>Save</button>", '<section id="checkout"><button>Save</button></section>'
    )
    binding.run(folder / mode, src, mode)
    receipt = json.loads((folder / mode / "review.json").read_bytes())
    errors = receipt["quality"]["errors"]
    assert receipt["test"]["exit_code"] == 0 and receipt["quality"]["mode"] == "assurance"
    assert receipt["final_exit"] == (10 if mode == "clean-api" else 0)
    assert sum("missing ordered UI action" in e for e in errors) == (
        4 if mode == "clean-api" else 0
    )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    folder = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "duplicate":
        duplicate(folder)
    else:
        assert mode in ("clean-click", "clean-api")
        binding_check(folder, mode)
