"""Distinguish actual engine calls from successful generic intent wrappers."""

import json

import pytest

from testence.assurance import UI_CHECKS, clock_steps
from testence.contracts import DocumentError, validate_document
from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Capability, Target, UnsupportedCapability
from testence.evidence import EvidenceWriter


class RecordingEngine:
    def capabilities(self):
        return {Capability.DOM}

    def __init__(self):
        self.calls = []

    def click(self, target, *, fast=False):
        self.calls.append(("click", target, fast))

    def element_fingerprint(self, target):
        return None

    def fill(self, target, value, *, fast=False):
        self.calls.append(("fill", target, value, fast))


def test_primitive_completion_is_distinct_from_a_generic_click_intent(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    engine = RecordingEngine()
    actions = Actions(engine, writer, "test_click")
    target = Target("css", "#save")
    with actions.step("Click Save", target):
        pass
    actions.click(target, intent="Click Save")
    events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    assert all("operation" not in event for event in events[:2])
    assert events[2]["operation"]["method"] == "click"
    assert events[2]["operation"]["dispatch"] == "not_called"
    assert events[3]["operation"]["dispatch"] == "returned"
    assert events[3]["operation"]["producer"] == "testence.dsl.steps.Actions.click"
    assert events[3]["operation"]["engine_type"].endswith(".RecordingEngine")
    assert engine.calls == [("click", target, False)]
    for event in events:
        validate_document(event, "evidence.schema.json")
    events[3]["operation"]["dispatch"] = "native_dispatched"
    with pytest.raises(DocumentError):
        validate_document(events[3], "evidence.schema.json")


def _events(writer):
    return [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]


def test_all_bound_ui_methods_have_a_public_evidence_contract(tmp_path):
    class FieldEngine(RecordingEngine):
        def expect_visible_value(self, target, value):
            self.calls.append((target, value))

    writer = EvidenceWriter(tmp_path, worker="")
    engine = FieldEngine()
    ex = Actions(engine, writer, "bound")
    field = Target("css", "#name")
    ex.expect_value(field, "synthetic-field-value", claim_id="name", assertion_id="name.visible")
    assert engine.calls == [(field, "synthetic-field-value")]
    assert "synthetic-field-value" not in writer.path.read_text(encoding="utf-8")
    steps = [e for e in _events(writer) if e["kind"] in {"step.start", "step.end"}]
    assert [step["operation"]["dispatch"] for step in steps] == ["not_called", "returned"]
    for step in steps:
        assert step["operation"]["method"] == "expect_value"
        validate_document(step, "evidence.schema.json")
        for method in sorted(UI_CHECKS):
            step["operation"].update(method=method, producer=f"testence.dsl.steps.Actions.{method}")
            validate_document(step, "evidence.schema.json")
        step["operation"]["method"] = "unreviewed"
        with pytest.raises(DocumentError):
            validate_document(step, "evidence.schema.json")


@pytest.mark.parametrize("action", ["click", "fill"])
@pytest.mark.parametrize("fast", [False, True])
def test_default_fast_and_input_privacy(tmp_path, action, fast):
    writer = EvidenceWriter(tmp_path, worker="")
    engine = RecordingEngine()
    actions = Actions(engine, writer, "test_operation")
    target = Target("css", "#control")
    if action == "click":
        actions.click(target, fast=fast)
        assert engine.calls == [("click", target, fast)]
    else:
        actions.fill(target, "synthetic-input-value", fast=fast)
        assert engine.calls == [("fill", target, "synthetic-input-value", fast)]
    events = _events(writer)
    assert events[-1]["operation"]["dispatch"] == "returned"
    assert events[0]["weakenings"] == (["fast-actionability"] if fast else [])
    assert "synthetic-input-value" not in writer.path.read_text(encoding="utf-8")


@pytest.mark.parametrize("action", ["click", "fill"])
@pytest.mark.parametrize("failure", ["capability", "lookup", "method"])
def test_failure_distinguishes_no_dispatch_and_a_raised_method(tmp_path, action, failure):
    class FailedEngine(RecordingEngine):
        def __getattribute__(self, name):
            if failure == "lookup" and name in {"click", "fill"}:
                raise RuntimeError("synthetic method lookup failure")
            return super().__getattribute__(name)

        def capabilities(self):
            return set() if failure == "capability" else {Capability.DOM}

        def click(self, *args, **kwargs):
            self.calls.append("invoked")
            raise RuntimeError("synthetic dispatch failure")

        def fill(self, *args, **kwargs):
            self.calls.append("invoked")
            raise RuntimeError("synthetic dispatch failure")

    writer = EvidenceWriter(tmp_path, worker="")
    engine = FailedEngine()
    actions = Actions(engine, writer, "test_operation")
    target = Target("css", "#control")
    with pytest.raises(UnsupportedCapability if failure == "capability" else StepFailed):
        if action == "click":
            actions.click(target)
        else:
            actions.fill(target, "input")
    assert _events(writer)[-1]["operation"]["dispatch"] == (
        "raised" if failure == "method" else "not_called"
    )
    assert engine.calls == (["invoked"] if failure == "method" else [])


def test_legacy_fill_and_nested_generic_wrapper(tmp_path):
    class LegacyEngine(RecordingEngine):
        def fill(self, target, value):
            self.calls.append((target, value))

    writer = EvidenceWriter(tmp_path, worker="")
    engine = LegacyEngine()
    actions = Actions(engine, writer, "test_operation")
    target = Target("css", "#control")
    with actions.step("Composite"):
        actions.fill(target, "legacy-input")
    events = _events(writer)
    assert "operation" not in events[0] and "operation" not in events[-1]
    assert events[2]["operation"]["dispatch"] == "returned"
    assert events[2]["depth"] == 1
    assert engine.calls == [(target, "legacy-input")]


def test_descriptor_survives_pack_projection_and_manifest(tmp_path):
    from testence.triage import assemble_pack
    from tests.test_pack import FakeEngine

    class PackEngine(FakeEngine, RecordingEngine):
        pass

    writer = EvidenceWriter(tmp_path, worker="")
    engine = PackEngine()
    engine.calls = []
    actions = Actions(engine, writer, "test_operation")
    actions.click(Target("css", "#save"))
    pack = assemble_pack(engine, writer, "test_operation", error="synthetic failed assertion")
    history = json.loads((pack / "events.json").read_text(encoding="utf-8"))
    operation = history["events"][1]["event"]["operation"]
    assert operation["dispatch"] == "returned"
    assert operation["engine_type"].endswith(".PackEngine")
    assert "native_dispatch" not in operation and "trusted_event" not in operation
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    assert "events.json" in {item["path"] for item in manifest["artifacts"]}


def test_native_escape_hatch_is_distinct_from_recorded_primitives(tmp_path):
    class NativeEngine(RecordingEngine):
        def capabilities(self):
            return {Capability.DOM, Capability.NATIVE}

        def native_page(self):
            return self

    writer = EvidenceWriter(tmp_path, worker="")
    engine = NativeEngine()
    actions = Actions(engine, writer, "test_operation")
    with actions.native("Unrecorded click") as page:
        page.click(Target("css", "#save"))
    events = _events(writer)
    assert [event["kind"] for event in events] == ["step.start", "native.used", "step.end"]
    assert all("operation" not in event for event in events)
    assert len(engine.calls) == 1


def test_interrupted_call_has_no_completion_claim(tmp_path):
    class InterruptedEngine(RecordingEngine):
        def click(self, *args, **kwargs):
            self.calls.append("invoked")
            raise KeyboardInterrupt

    writer = EvidenceWriter(tmp_path, worker="")
    engine = InterruptedEngine()
    actions = Actions(engine, writer, "test_operation")
    with pytest.raises(KeyboardInterrupt):
        actions.click(Target("css", "#save"))
    events = _events(writer)
    assert [event["kind"] for event in events] == ["step.start"]
    assert events[0]["operation"]["dispatch"] == "not_called"
    assert engine.calls == ["invoked"]  # start alone cannot describe subsequent dispatch


class ClockEngine(RecordingEngine):
    def capabilities(self):
        return {Capability.DOM, Capability.CLOCK}

    def clock_install(self, value):
        self.calls.append(value)

    def clock_run_for(self, ticks):
        if ticks == "bad":
            raise RuntimeError("invalid duration")
        self.calls.append(ticks)

    clock_pause_at = clock_set_fixed_time = clock_install

    def clock_resume(self):
        self.calls.append(None)


def test_explicit_context_recording_starts_at_call_and_follows_identity(tmp_path):
    class EqualEngine(ClockEngine):
        def __eq__(self, other):
            return True

    writer = EvidenceWriter(tmp_path, worker="")
    primary = EqualEngine()
    ex = Actions(primary, writer, "switch")
    target = Target("css", "#submit")
    ex.click(target)
    first = ex.record_browser_context()
    assert first and first == ex.record_browser_context()
    ex.click(target)
    ex.engine = EqualEngine()
    ex.fill(target, "synthetic-input")
    second = ex.record_browser_context()
    assert second and second != first
    ex.clock.run_for(0)
    ex.engine = primary
    ex.click(target)
    assert ex.record_browser_context() == first
    events = _events(writer)
    assert all("browser_context" not in e["operation"] for e in events[:2])
    assert [e["operation"]["browser_context"] for e in events[2:]] == (
        [first] * 2 + [second] * 4 + [first] * 2
    )
    for event in events:
        validate_document(event, "evidence.schema.json")
    assert "synthetic-input" not in writer.path.read_text(encoding="utf-8")
    assert Actions(primary, writer, "new").record_browser_context() not in {first, second}


def test_clock_context_is_per_engine_and_never_records_arbitrary_moments(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    primary = ClockEngine()
    ex = Actions(primary, writer, "clock")
    ex.clock.install("private date", intent="set up")
    ex.engine = ClockEngine()
    ex.clock.set_fixed_time("another date", intent="freeze")
    ex.clock.pause_at("pause date", intent="pause")
    ex.clock.resume()
    ex.engine = primary
    ex.clock.run_for(0)
    events = _events(writer)
    for event in events:
        validate_document(event, "evidence.schema.json")
    assert "date" not in json.dumps([e["operation"] for e in events])
    assert primary.calls == ["private date", 0]
    calls = [e["operation"] for e in clock_steps(events)]
    assert calls[0]["preset"] is True
    assert calls[-1]["ticks"] == 0
    first, second, pause, resume, back = [c["browser_context"] for c in calls]
    assert first == back != second == pause == resume
    events[-1]["operation"]["ticks"] = True
    with pytest.raises(DocumentError):
        validate_document(events[-1], "evidence.schema.json")


def test_clock_dispatch_failure_has_no_success_record(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    ex = Actions(ClockEngine(), writer, "clock")
    with pytest.raises(StepFailed):
        ex.clock.run_for("bad", intent="advance")
    events = _events(writer)
    assert events[-1]["operation"]["dispatch"] == "raised"
    assert "ticks" not in events[-1]["operation"]
    with pytest.raises(ValueError, match="did not complete"):
        clock_steps(events)


@pytest.mark.parametrize(
    "damage",
    [
        "start",
        "end",
        "duplicate",
        "interrupted",
        "mixed",
        "attempt",
        "dispatch",
        "ticks",
        "method",
        "engine",
        "extra",
        "context",
    ],
)
def test_clock_review_rejects_damaged_steps(tmp_path, damage):
    writer = EvidenceWriter(tmp_path, worker="")
    ex = Actions(ClockEngine(), writer, "clock")
    with ex.step("advance"):
        pass
    assert not clock_steps(_events(writer))
    ex.clock.run_for(60000, intent="advance")
    events = _events(writer)[-2:]
    assert len(clock_steps(events)) == 1
    if damage == "start":
        events.pop(0)
    elif damage == "end":
        events.pop()
    elif damage == "duplicate":
        events.extend(events[:])
    elif damage == "interrupted":
        events.insert(1, {"kind": "test.end"})
    elif damage == "mixed":
        events.extend({**e, "step": "s7", "test": "other"} for e in events[:])
    elif damage == "attempt":
        events[-1]["attempt_id"] = "other"
    elif damage == "dispatch":
        events[-1]["operation"]["dispatch"] = "raised"
    else:
        patch = {
            "ticks": {"ticks": True},
            "method": {"method": "clock_fast_forward"},
            "engine": {"engine_type": ""},
            "extra": {"preset": False},
            "context": {"browser_context": ""},
        }[damage]
        for event in events:
            event["operation"].update(patch)
    with pytest.raises(ValueError):
        clock_steps(events)


@pytest.mark.parametrize("case", ["select", "clear", "capability", "lookup", "raised"])
def test_upload_contract_and_private_paths(tmp_path, case):
    class Picker(RecordingEngine):
        def capabilities(self):
            return {Capability.DOM} if case == "capability" else {Capability.DOM, Capability.FILES}

        def __getattribute__(self, name):
            if name == "upload" and case == "lookup":
                raise RuntimeError("no chooser")
            return super().__getattribute__(name)

        def upload(self, target, paths):
            self.calls.append((target, paths))
            if case == "raised":
                raise FileNotFoundError(paths[0])

        def element_fingerprint(self, target):
            return {"text": "private-file.txt"}

    writer = EvidenceWriter(tmp_path, worker="")
    picker = Picker()
    actions = Actions(picker, writer, "test_picker")
    target = Target("testid", "picker")
    paths = [] if case == "clear" else [str(tmp_path / "private-file.txt")]
    if case in ("select", "clear"):
        actions.upload(target, paths)
    else:
        with pytest.raises(UnsupportedCapability if case == "capability" else StepFailed) as exc:
            actions.upload(target, paths)
        assert "private-file" not in str(exc.value)
        if case == "raised":
            assert "FileNotFoundError" in str(exc.value)
    assert "private-file" not in writer.path.read_text(encoding="utf-8")
    start, end = _events(writer)
    called = case not in ("capability", "lookup")
    assert picker.calls == ([(target, paths)] if called else [])
    assert start["operation"]["dispatch"] == "not_called"
    assert end["operation"]["dispatch"] == (
        "raised" if case == "raised" else "returned" if called else "not_called"
    )
    for edge in (start, end):
        assert edge["operation"]["has_paths"] is bool(paths)
        validate_document(edge, "evidence.schema.json")
        edge["operation"]["method"] = "click"
        with pytest.raises(DocumentError):
            validate_document(edge, "evidence.schema.json")
        edge["operation"]["method"] = "upload"
        del edge["operation"]["has_paths"]
        with pytest.raises(DocumentError):
            validate_document(edge, "evidence.schema.json")
