"""Cross-run comparisons on sanitized ledgers, including deliberate defects."""

from __future__ import annotations

import json

import pytest

from testence.cli import main
from testence.evidence import EvidenceWriter
from testence.metrics import aggregate


def _run(
    root,
    run_id,
    statuses=("passed",),
    *,
    build="v1",
    end_build="v1",
    dataset="set-1",
    kind="ordinary",
    control=None,
    profile="test",
    browser="chromium",
    reuse=False,
    page="test",
    mode="isolated",
    revisions=("t1", "p1", "policy"),
    complete=True,
    project="shop",
    variant="default",
    changed=False,
):
    with EvidenceWriter(root, run_id=run_id, worker="", project_id=project) as w:
        fp = dict(
            profile=profile,
            browser_channel=browser,
            execution_mode=mode,
            browser_reuse=reuse,
            base_url="https://private-canary.invalid",
        )
        if page:
            fp["page_reuse"] = page
        w.emit("run.start", fingerprint=fp, **({"control": {"name": control}} if control else {}))

        def target(phase, version):
            if version is not None:
                fields = {"build": version}
                if dataset:
                    fields["dataset"] = dataset
                if kind:
                    fields["stability_kind"] = kind
                w.emit(
                    "target.info", phase=phase, fields=fields, changed=changed and phase == "end"
                )

        target("start", build)
        for i, status in enumerate(statuses):
            case = f"case-{i}"
            attempts = status.split("/")
            for j, outcome in enumerate(attempts, start=1):
                w.bind_test(
                    case,
                    identity={
                        "case_id": case,
                        "variant_id": variant,
                        "attempt_id": f"attempt-controller-{j}",
                    },
                    test_digest=revisions[0],
                    plan_digest=revisions[1],
                    policy_digest=revisions[2],
                )
                w.emit("test.start", test=case, code=revisions[0])
                extra = {}
                if j < len(attempts):
                    extra["rerun"] = True
                elif j > 1:
                    extra.update(retries=j - 1, flaky=outcome == "passed")
                w.emit("test.end", test=case, status=outcome, **extra)
                w.unbind_test(case)
        if complete:
            target("end", end_build)
            w.emit("run.end", run_status="passed")
    return w.run_dir


def _labels(root, labels):
    path = root / "labels.json"
    path.write_text(json.dumps({"schema": "testence/series/1", "runs": labels}), encoding="utf-8")
    return path


def test_one_of_ten_first_outcomes_differs_without_conflating_recovery(tmp_path):
    a = _run(tmp_path, "a", ["passed"] * 10)
    b = _run(tmp_path, "b", ["failed/passed"] + ["passed"] * 9)
    doc = aggregate([a, b, a])
    assert doc["runs"] == 3 and doc["interaction_flake_rate"] == 0.1
    s = doc["stability"]
    assert s["schema"] == "testence/stability/1"
    assert s["duplicate_run_ids"] == {"a": 1}
    assert s["ordinary"] == {"compared": 10, "different": 1, "rate": 0.1}
    (change,) = s["series"][0]["changes"]
    assert change["case_id"] == "case-0"
    assert change["first_attempts"] == {"a": "passed", "b": "failed"}
    assert s["runs"][1]["execution"] == {"passed": 10}
    assert s["runs"][1]["first_attempts"] == {"passed": 9, "failed": 1}
    assert s["runs"][1]["reruns"] == s["runs"][1]["passed_after_retry"] == 1
    assert "private-canary" not in json.dumps(s)


def test_same_first_failure_twice_is_stable_even_if_a_retry_passed(tmp_path):
    a = _run(tmp_path, "a", ["failed/passed"])
    b = _run(tmp_path, "b", ["failed"])
    doc = aggregate([a, b])
    assert doc["interaction_flake_rate"] == 1
    assert doc["stability"]["ordinary"] == {"compared": 1, "different": 0, "rate": 0}


@pytest.mark.parametrize(
    "change",
    [
        {"build": "v2", "end_build": "v2"},
        {"dataset": "set-2"},
        {"kind": "restored"},
        {"profile": "nightly"},
        {"browser": "firefox"},
        {"reuse": True},
        {"page": "module"},
        {"mode": "attached"},
        {"project": "another"},
        {"variant": "other"},
        {"revisions": ("t2", "p1", "policy")},
        {"revisions": ("t1", "p2", "policy")},
        {"revisions": ("t1", "p1", "new")},
    ],
)
def test_different_inputs_never_vote_together(tmp_path, change):
    a = _run(tmp_path, "a")
    b = _run(tmp_path, "b", ["failed"], **change)
    s = aggregate([a, b])["stability"]
    assert s["ordinary"] == {"compared": 0, "different": 0, "rate": None}
    assert sum(row["single_observations"] for row in s["series"]) == 2


def test_damaged_and_moving_runs_stay_visible_outside_rate(tmp_path):
    runs = [
        _run(tmp_path, "a"),
        _run(tmp_path, "b", ["failed"], end_build="v2"),
        _run(tmp_path, "c", ["failed"], changed=True),
        _run(tmp_path, "d", ["failed"], complete=False),
        _run(tmp_path, "e", ["failed"], end_build=None),
        _run(tmp_path, "f", ["failed"], dataset=None),
        _run(tmp_path, "g", ["failed"], revisions=("t1", "unknown", "policy")),
    ]
    s = aggregate(runs)["stability"]
    assert s["ordinary"]["rate"] is None
    assert s["excluded_runs"]["target_changed"] == 2
    assert s["excluded_runs"]["incomplete_run"] == 1
    assert s["excluded_runs"]["incomplete_target"] == 2
    assert s["excluded_runs"]["missing_dataset"] == 1
    assert s["runs"][-1]["excluded_cases"] == {"missing_revision": 1}
    assert all(r["execution"] == {"failed": 1} for r in s["runs"][1:])


def test_missing_skipped_and_broken_are_distinct(tmp_path):
    a = _run(tmp_path, "a", ["passed"] * 4)
    b = _run(tmp_path, "b", ["passed", "broken", "skipped"])
    s = aggregate([a, b])["stability"]
    assert s["ordinary"] == {"compared": 1, "different": 0, "rate": 0}
    assert s["runs"][1]["missing_cases"] == 1
    assert s["runs"][1]["infrastructure_errors"] == 1
    assert s["runs"][1]["excluded_cases"] == {"broken": 1, "skipped": 1}
    assert s["series"][0]["single_observations"] == 3


def test_manifest_labels_legacy_controls_without_overriding_evidence(tmp_path):
    old = dict(kind=None, build=None, end_build=None, page=None)
    runs = [_run(tmp_path, "a", **old), _run(tmp_path, "b", **old)]
    labels = {
        k: dict(kind="ordinary", build="synthetic", dataset="examples", page_reuse="test")
        for k in ("a", "b")
    }
    for name, n in (("x", 1), ("y", 4), ("z", 7)):
        runs.append(_run(tmp_path, name, ["failed"] * n + ["passed"] * (10 - n), **old))
        labels[name] = dict(labels["a"], kind="defect", control=name)
    initial = aggregate(runs)["stability"]
    assert initial["ordinary"]["rate"] is None
    assert initial["excluded_runs"]["missing_build"] == 5
    manifest = _labels(tmp_path, labels)
    out = tmp_path / "metrics.json"
    assert (
        main(["metrics", *map(str, runs), "--series-manifest", str(manifest), "-o", str(out)]) == 0
    )
    s = json.loads(out.read_text(encoding="utf-8"))["stability"]
    assert s["ordinary"] == {"compared": 1, "different": 0, "rate": 0}
    assert [r["execution"]["failed"] for r in s["runs"] if r["kind"] == "defect"] == [1, 4, 7]
    assert len(s["series"]) == 4


def test_control_cannot_be_relabelled_or_erase_a_build_change(tmp_path):
    a = _run(tmp_path, "a", kind=None, control="drop")
    b = _run(tmp_path, "b", end_build="v2")
    labels = _labels(
        tmp_path, {"a": {"kind": "ordinary"}, "b": {"kind": "ordinary", "build": "v1"}}
    )
    s = aggregate([a, b], series_manifest=labels)["stability"]
    assert s["runs"][0]["kind"] == "defect"
    assert "conflicting_kind" in s["runs"][0]["reasons"]
    assert "target_changed" in s["runs"][1]["reasons"]
    assert not s["series"]


def test_conflicting_run_id_cannot_be_chosen_by_input_order(tmp_path):
    a = _run(tmp_path / "one", "a")
    other = _run(tmp_path / "two", "a", ["failed"])
    b = _run(tmp_path, "b")
    for run_dirs in ([a, b, other], [other, b, a]):
        s = aggregate(run_dirs)["stability"]
        assert s["ordinary"]["rate"] is None
        assert s["excluded_runs"]["conflicting_run_id"] == 1


@pytest.mark.parametrize(
    "payload",
    [
        '{"schema":"testence/series/1","runs":{"a":{},"a":{}}}',
        '{"schema":"testence/series/1","runs":{"a":{"kind":"ordinary","env":"SECRET-CANARY"}}}',
        '{"schema":"testence/series/1","runs":{"typo":{"kind":"ordinary"}}}',
        '{"schema":"wrong","runs":{}}',
    ],
)
def test_bad_manifest_does_not_replace_metrics_or_echo_values(tmp_path, payload, capsys):
    run = _run(tmp_path, "a")
    manifest = tmp_path / "series.json"
    manifest.write_text(payload, encoding="utf-8")
    out = tmp_path / "metrics.json"
    out.write_text("unchanged", encoding="utf-8")
    assert main(["metrics", str(run), "--series-manifest", str(manifest), "-o", str(out)]) == 2
    assert "SECRET-CANARY" not in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "unchanged"
