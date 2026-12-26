"""Parameter semantics of the export model: last dict per attempt, copies, reruns."""

from testence.export import LoadedRun
from testence.identity import proof_id

NAME = "test_param_forms.py:<redacted>"
MISSING = object()


def case(variant):
    return dict(
        project_id="demo",
        case_id="save",
        variant_id=variant,
        nodeid=NAME,
        display_name=f"form-{variant}",
    )


def attempt(variant, worker, number, start=MISSING, end=MISSING, *, rerun=False, retries=0):
    aid = f"attempt-{worker}-{number}"
    common = dict(
        case(variant),
        worker=worker,
        test=NAME,
        attempt_id=aid,
        proof_id=proof_id("trial", "save", variant, aid),
    )
    first = dict(common, kind="test.start")
    last = dict(
        common,
        kind="test.end",
        status="failed" if rerun else "passed",
        retries=retries,
        **({"rerun": True} if rerun else {}),
    )
    for event, params in ((first, start), (last, end)):
        if params is not MISSING:
            event["parameters"] = params
    return [first, last]


def load(workers, *events):
    raw = [dict(kind="run.start", worker="controller")]
    for worker, variants in workers:
        cases = [case(v) for v in variants]
        raw.append(
            dict(
                kind="collection.end",
                worker=worker,
                cases=cases,
                selected=len(cases),
                nodeids=[c["nodeid"] for c in cases],
            )
        )
    raw += [*events, dict(kind="run.end", worker="controller", run_status="passed", exit_code=0)]
    raw = [
        dict(e, v="testence/2", run="trial", run_id="trial", seq=i) for i, e in enumerate(raw, 1)
    ]
    run = LoadedRun.from_events(raw)
    assert not run.integrity_errors
    return raw, run


def test_last_dict_wins_even_when_type_changes_from_one_to_true():
    _, run = load([("gw0", "a")], *attempt("a", "gw0", 1, {"n": 1}, {"n": True}))
    assert run.tests[0].parameters == {"n": "True"}


def test_last_empty_dict_clears_parameters():
    _, run = load([("gw0", "a")], *attempt("a", "gw0", 1, {"a": "x"}, {}))
    assert run.tests[0].parameters == {}


def test_non_dict_parameters_are_ignored():
    _, run = load([("gw0", "a")], *attempt("a", "gw0", 1, {"a": "x"}, ["a", "y"]))
    assert run.tests[0].parameters == {"a": "x"}


def test_parameters_are_a_separate_copy():
    raw, run = load([("gw0", "a")], *attempt("a", "gw0", 1, {"a": "x"}))
    test = run.tests[0]
    next(e for e in raw if "parameters" in e)["parameters"]["a"] = "raw"
    loaded = next(e for e in run.events if isinstance(e.get("parameters"), dict))
    loaded["parameters"]["a"] = "event"
    assert test.parameters == {"a": "x"}
    test.parameters["a"] = "model"
    assert loaded["parameters"] == {"a": "event"}


def test_rerun_keeps_own_parameters():
    _, run = load(
        [("gw0", "a")],
        *attempt("a", "gw0", 1, {"seed": "1"}, rerun=True),
        *attempt("a", "gw0", 2, {"seed": "2"}, retries=1),
    )
    assert len(run.tests) == 1
    test = run.tests[0]
    assert test.parameters == {"seed": "2"}
    assert [r.parameters for r in test.reruns] == [{"seed": "1"}]


def test_same_nodeid_on_different_workers_does_not_share_parameters():
    b_start, b_end = attempt("b", "gw1", 1, {"v": "b"})
    a_start, a_end = attempt("a", "gw0", 1, {"v": "a"}, {"v": "a2"})
    _, run = load([("gw1", "ab"), ("gw0", "ab")], b_start, a_start, a_end, b_end)
    assert [t.parameters for t in run.tests] == [{"v": "b"}, {"v": "a2"}]


def test_step_parameters_materialized_once_even_without_terminal_parameters():
    class Counted(dict):
        reads = 0

        def items(self):
            self.reads += 1
            return super().items()

    first, last = attempt("a", "gw0", 1)
    original, latest = Counted(page=1), Counted(page=2)
    _, run = load(
        [("gw0", "a")],
        dict(first, parameters=original),
        dict(first, kind="step.start", step="s1", parameters=original),
        dict(first, kind="step.end", step="s1", status="ok", parameters=latest),
        last,
    )
    assert run.tests[0].parameters == {"page": "2"}
    assert (original.reads, latest.reads) == (0, 1)


def test_partial_legacy_fields_keep_the_last_nonempty_values():
    run = LoadedRun.from_events(
        [
            dict(kind="test.start", test="direct", project_id="trial", parameters={"v": 2}),
            dict(kind="test.end", test="direct", status="passed", case_id="late", proof_id="p"),
        ]
    )
    (test,) = run.tests
    assert (test.project_id, test.case_id, test.variant_id) == ("trial", "late", "default")
    assert test.proof_id == "p" and test.parameters == {"v": "2"}
