"""One fresh discovery for a declared group of independently bound scenarios."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .config import Settings
from .contracts import load_plan
from .contracts._validation import known_fields, mapping, optional_text, text
from .contracts.plan import PlanSpec
from .discovery import explore
from .engine import Target
from .evidence.sanitize import REDACTED, sanitize
from .readiness import prepare_plan
from .ui_policy import missing_ui_claims, ui_rules

SCHEMA = "testence/authoring-batch/1"


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 2)


def _unknown(value: str | None) -> bool:
    return (
        not value
        or value.casefold() in {"?", "unknown", "todo", "tbd", "неизвестно", "уточнить"}
        or REDACTED in value
    )


def _node_file(project: Path, node: str) -> Path:
    name, separator, test = node.partition("::")
    path = (project / name).resolve()
    if (
        not separator
        or not test.strip()
        or name.startswith("-")
        or Path(name).is_absolute()
        or path.suffix != ".py"
        or not path.is_relative_to(project)
        or any(c in node for c in "\r\n\x00")
        or test.endswith("::")
    ):
        raise ValueError("node must be a project-relative pytest file.py::test_name")
    return path


def _action(raw: Any) -> dict[str, Any]:
    spec = mapping(raw, "action")
    known_fields(spec, {"role", "name", "within", "method"}, "action")
    role = text(spec, "role", "action")
    if role not in ("button", "textbox"):
        raise ValueError("action.role must be button or textbox")
    action: dict[str, Any] = {"role": role, "name": text(spec, "name", "action")}
    if "method" in spec:
        method = text(spec, "method", "action")
        if method != "click" and not (method == "fill" and role == "textbox"):
            raise ValueError("action.method must be click or fill on a textbox")
        action["method"] = method
    if "within" in spec:
        where = "action.within"
        scope = mapping(spec["within"], where)
        if "testid" in scope:
            known_fields(scope, {"testid"}, where)
            parent = {"testid": text(scope, "testid", where)}
        else:
            known_fields(scope, {"role", "name"}, where)
            parent = {"role": text(scope, "role", where)}
            if parent["role"] not in {
                "main",
                "region",
                "dialog",
                "form",
                "group",
                "row",
                "listitem",
                "navigation",
                "complementary",
            }:
                raise ValueError("unsupported action.within.role")
            if "name" in scope:
                parent["name"] = text(scope, "name", where)
        if any(_unknown(value) for value in parent.values()):
            raise ValueError("action.within requires an explicit scope")
        action["within"] = parent
    return action


def _target(action: dict[str, Any]) -> Target:
    parent = None
    if scope := action.get("within"):
        parent = (
            Target("testid", scope["testid"])
            if "testid" in scope
            else Target("role", scope["role"], name=scope.get("name"), exact=True)
        )
    return Target("role", action["role"], name=action["name"], exact=True, within=parent)


def _gesture(action: dict[str, Any]) -> tuple[str, str]:
    method = action.get("method", "fill" if action["role"] == "textbox" else "click")
    return method, _target(action).describe()


def _check_actions(row: dict[str, Any]) -> None:
    """Compare proposed gestures only. No navigation or proof of assertion boundaries."""
    offered = [_gesture(a) for a in row["actions"]]
    rules = {a["assertion_id"]: a["ui_rule"] for a in row["assertions"] if "ui_rule" in a}
    # ui_rules validates acyclic predecessors. Their declaration order is arbitrary.
    ends: dict[str, int] = {}
    for aid in rules:
        chain = []
        current = aid
        while current in rules and current not in ends:
            chain.append(current)
            rule = rules[current]
            current = rule.get("transition_from") or rule.get("actions_after")
        cursor = ends.get(current, 0)
        for key in reversed(chain):
            rule = rules[key]
            required = rule.get("actions", [])
            for i, step in enumerate(required):
                expected = step["method"], step["target"]
                # Extra setup may precede a transition, never split its sequence.
                stop = cursor + 1 if i and "transition_from" in rule else len(offered)
                try:
                    cursor = offered.index(expected, cursor, stop) + 1
                except ValueError:
                    proposed = " ".join(offered[cursor]) if cursor < len(offered) else "(none)"
                    for missing in required[i:]:
                        row["questions"].append(
                            f"{key}: verify {missing['method']} {missing['target']} live in order "
                            f"on its intended screen. Next proposed here: {proposed}."
                        )
                    cursor = len(offered)
                    break
            ends[key] = cursor


def _rows(plan: PlanSpec, cases: Any, project: Path, profile: str) -> list[dict[str, Any]]:
    if not isinstance(cases, list) or not cases:
        raise ValueError("group.cases must be a non-empty array")
    scenarios = {s.id: s for s in plan.scenarios}
    gaps = missing_ui_claims(plan)
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    nodes: set[tuple[Path, str]] = set()
    for i, raw in enumerate(cases):
        start = time.perf_counter()
        where = f"group.cases[{i}]"
        item = mapping(raw, where)
        known_fields(
            item,
            {"case_id", "node", "actions", "precondition", "cleanup", "seed_assertions"},
            where,
        )
        case = text(item, "case_id", where)
        if case in seen or case not in scenarios:
            raise ValueError(f"{where} has a duplicate or unknown case_id")
        seen.add(case)
        node = text(item, "node", where)
        path = _node_file(project, node)
        key = (path, node.partition("::")[2])
        if key in nodes:
            raise ValueError("each case needs its own pytest node")
        nodes.add(key)
        actions = item.get("actions", [])
        if not isinstance(actions, list):
            raise ValueError(f"{where}.actions must be an array")
        requested = [_action(action) for action in actions]
        scenario = scenarios[case]
        precondition = optional_text(item, "precondition", where)
        questions = []
        if _unknown(precondition):
            questions.append("Specify the precondition for this case.")
        if not requested:
            questions.append("Identify the actions on this starting screen.")
        seeds = item.get("seed_assertions", [])
        specs = [a for a in plan.assertions if a.claim_id in scenario.claims]
        if not any(a.required and a.oracle == "ui" for a in specs):
            questions.append("Add a required UI assertion to the approved plan for this screen.")
        for cid in scenario.claims:
            if cid in gaps:
                questions.append(f"Bind a required UI assertion for {cid}.")
        if (
            not isinstance(seeds, list)
            or not all(isinstance(s, str) for s in seeds)
            or not set(seeds) <= {a.id for a in specs if a.expected is None}
        ):
            raise ValueError(
                "seed_assertions must reference this case's assertions without expected"
            )
        checks = []
        for a in specs:
            source = "plan" if a.expected is not None else "seed" if a.id in seeds else None
            if a.required and (not source or (source == "plan" and _unknown(a.expected))):
                questions.append(f"Clarify the expected result for {a.id}.")
            checks.append(
                {
                    "claim_id": a.claim_id,
                    "assertion_id": a.id,
                    "oracle": a.oracle,
                    "required": a.required,
                    "expected": a.expected,
                    "source": source,
                }
            )
        for cid in scenario.claims:
            if not any(a.claim_id == cid for a in specs):
                questions.append(f"Specify a bound assertion for {cid}.")
        argv = ["testence", "debug", node, "--project", str(project), "--json"]
        if profile:
            argv.extend(["--profile", profile])
        rows.append(
            {
                "case_id": case,
                "title": scenario.title,
                "node": node,
                "claims": list(scenario.claims),
                "precondition": precondition,
                "cleanup": optional_text(item, "cleanup", where),
                "actions": requested,
                "assertions": checks,
                "questions": questions,
                "debug_argv": argv,
                "preparation_ms": _ms(start),
            }
        )
    # The same gesture can have different outcomes only under distinguishable inputs.
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        signature = tuple(_gesture(a) for a in row["actions"])
        condition = " ".join((row["precondition"] or "").casefold().split())
        groups.setdefault((signature, condition), []).append(row)
    for group in groups.values():
        outcomes = {
            tuple((a["oracle"], a["expected"], a["source"]) for a in r["assertions"]) for r in group
        }
        if len(outcomes) > 1:
            for row in group:
                row["questions"].append(
                    "Same actions, different outcomes. Distinguish the preconditions."
                )
    return rows


def _previous(path: Path | None, key: str) -> dict[str, str | None]:
    if path is None:
        return {}
    doc = mapping(json.loads(path.read_text(encoding="utf-8-sig")), "previous")
    if doc.get("schema") != SCHEMA or doc.get("group_digest") != key:
        raise ValueError("previous report belongs to a different group or plan. Start a new batch.")
    files = doc.get("files")
    if not isinstance(files, list) or not all(
        isinstance(f, dict) and isinstance(f.get("path"), str) for f in files
    ):
        raise ValueError("invalid previous file list")
    return {f["path"]: f.get("sha256") for f in files}


def batch(
    plan_path: Path,
    group_path: Path,
    project: Path,
    *,
    profile: str = "",
    previous: Path | None = None,
) -> dict[str, Any]:
    """Prepare a group without importing, running or rewriting its tests."""
    start = time.perf_counter()
    project = project.resolve()
    plan = load_plan(plan_path)
    rules = ui_rules(plan)
    settings = Settings.load(project, profile=profile or None)
    group = mapping(json.loads(group_path.read_text(encoding="utf-8-sig")), "group")
    known_fields(group, {"screen", "role", "state", "build", "marker", "cases"}, "group")
    scope = {k: text(group, k, "group") for k in ("screen", "role", "state", "build")}
    screen = scope["screen"]
    if (
        not screen.startswith("/")
        or screen.startswith("//")
        or "\\" in screen
        or not settings.base_url
    ):
        raise ValueError("screen must be a path on the configured base_url")
    marker = optional_text(group, "marker", "group")
    rows = _rows(plan, group.get("cases"), project, profile)
    key = hashlib.sha256(
        json.dumps(
            [plan.digest, group, settings.base_url, settings.profile], sort_keys=True
        ).encode()
    ).hexdigest()
    before = _previous(previous, key)
    files: dict[str, dict[str, Any]] = {}
    readiness = prepare_plan(plan_path, project, profile=profile or None)
    if readiness["plan"]["digest"] != plan.digest:
        raise ValueError("plan changed during preparation")
    prepared = {s["id"]: s for s in readiness["scenarios"]}
    probes: dict[Target, dict[str, Any]] = {}
    secrets = settings.redaction_values()
    policy = settings.redaction_policy()
    context = {**scope, "marker": marker, "profile": readiness["profile"]}
    hidden = sanitize(context, secrets=secrets, policy=policy, limit=2000) != context
    for row in rows:
        path = _node_file(project, row["node"])
        name = path.relative_to(project).as_posix()
        if name not in files:
            digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            status = "missing" if digest is None else "kept"
            if digest and name in before:
                status = "unchanged" if before[name] == digest else "changed"
            files[name] = {"path": name, "status": status, "sha256": digest}
        row["file"] = name
        for check in row["assertions"]:
            if check["assertion_id"] in rules:
                check["ui_rule"] = rules[check["assertion_id"]]
        row["blockers"] = prepared[row["case_id"]]["blockers"]
        row["missing_oracles"] = sorted(
            {
                a["oracle"]
                for a in row["assertions"]
                if a["required"] and a["oracle"] not in readiness["oracle_adapters"]
            }
        )
        if any(_unknown(v) for v in scope.values()):
            row["questions"].append("Clarify screen, role, state and build.")
        if hidden or sanitize(row, secrets=secrets, policy=policy, limit=2000) != row:
            row["questions"].append("Use bounded, non-sensitive inputs and targets.")
            continue
        # Keep the map diagnostic even on a mismatch. Only probe author inputs.
        if not (row["blockers"] or row["questions"]):
            for action in row["actions"]:
                probes[_target(action)] = {k: v for k, v in action.items() if k != "method"}
        _check_actions(row)
    parents = dict.fromkeys(t.within for t in probes if t.within is not None)
    if len(probes) + len(parents) > 200:
        raise ValueError("at most 200 distinct action and scope addresses per screen")
    shared_ms = round(max(0.0, _ms(start) - sum(r["preparation_ms"] for r in rows)), 2)
    page = None
    catalog = []
    discovery_ms = 0.0
    if probes:
        start = time.perf_counter()
        targets = tuple(probes) + tuple(parents)
        marker_probe = (Target("testid", marker),) if marker else ()
        page = explore(project, screen, profile=profile, limit=200, probe=targets + marker_probe)
        discovery_ms = _ms(start)
        observations = page.pop("probes")
        current = urlsplit(page["url"])
        expected = urlsplit(settings.base_url.rstrip("/") + screen)
        same = current == expected
        if marker:
            same = same and observations.pop()["visible"]
        observed = dict(zip(targets, observations, strict=True))
        by_address = {}
        for target, address in probes.items():
            observation = observed[target]
            parent = observed[target.within] if target.within else None
            entry = {
                **address,
                **observation,
                **({"scope_probe": parent} if parent is not None else {}),
                "usable": bool(
                    same
                    and observation["visible"]
                    and observation["matches"] == 1
                    and not _unknown(target.name)
                    and (parent is None or (parent["visible"] and parent["matches"] == 1))
                ),
            }
            catalog.append(entry)
            by_address[target] = entry
        for row in rows:
            if row["blockers"] or row["questions"]:
                continue
            if not same:
                row["questions"].append("Check the final URL and starting state marker.")
            for i, action in enumerate(row["actions"], 1):
                target = _target(action)
                observation = by_address[target]
                if not observation["usable"]:
                    row["questions"].append(
                        f"Check action {i} ({target.describe()}) live on the intended screen "
                        "or scope it explicitly."
                    )
    for row in rows:
        blocked = row["blockers"] or row["questions"]
        row["status"] = "blocked" if blocked else "ready_to_author"
        if blocked:
            row["debug_argv"] = None
    report = {
        "schema": SCHEMA,
        "group_digest": key,
        "plan": readiness["plan"],
        "scope": context,
        "status": "blocked" if any(r["status"] == "blocked" for r in rows) else "ready_to_author",
        "shared": {
            "preparation_ms": shared_ms,
            "discovery_ms": discovery_ms,
            "maps": int(page is not None),
        },
        "actions": catalog,
        "cases": rows,
        "files": list(files.values()),
    }
    cleaned: dict[str, Any] = sanitize(report, secrets=secrets, policy=policy, limit=2000)
    cleaned["map"] = page
    return cleaned
