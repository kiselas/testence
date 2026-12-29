from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import unquote

from testence import __version__
from testence.contracts.verdict import Verdict

ROOT = Path(__file__).parents[1]


def test_readme_verdict_example_matches_the_public_contract() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = re.search(
        r"A verdict is a versioned document.*?```json\n(.*?)\n```",
        readme,
        re.DOTALL,
    )
    assert block is not None

    verdict = Verdict.from_dict(json.loads(block.group(1)))

    assert verdict.plan_id == "widgets.create"
    assert verdict.claim_ids == ("widgets.create.persisted",)


def test_testops_recipes_preserve_test_exit_and_name_the_current_limit() -> None:
    for relative in ("docs/en/reporting.md", "docs/ru/reporting.md"):
        guide = (ROOT / relative).read_text(encoding="utf-8")
        assert "|| true" not in guide
        assert 'TESTENCE_RUN_ID="r-${CI_PIPELINE_ID}-${CI_JOB_ID}"' in guide
        assert "TEST_EXIT=$?" in guide
        assert 'exit "$TEST_EXIT"' in guide
        assert "ALLURE_TESTPLAN_PATH" in guide


def _current_docs() -> list[Path]:
    files = [ROOT / name for name in ("README.md", "SECURITY.md", "SUPPORT.md", "CONTRIBUTING.md")]
    for language in ("en", "ru"):
        files.extend((ROOT / "docs" / language).rglob("*.md"))
    return files


def test_current_documentation_has_no_broken_local_links() -> None:
    broken: list[str] = []
    for document in _current_docs():
        text = document.read_text(encoding="utf-8")
        for target in re.findall(r"!?\[[^]]*\]\(([^)]+)\)", text):
            target = target.strip().strip("<>").split("#", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            path = (document.parent / unquote(target)).resolve()
            if not path.exists():
                broken.append(f"{document.relative_to(ROOT)} -> {target}")
    assert not broken, "\n".join(broken)


def test_readme_links_resolve_on_pypi() -> None:
    """The README is the PyPI description, where a relative link has no repository to
    resolve against: two `docs/en/authoring-loop.md` links shipped broken in 0.1.0a2."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    relative = [
        target
        for target in re.findall(r"!?\[[^]]*\]\(([^)]+)\)", readme)
        if not target.strip().startswith(("http://", "https://", "mailto:", "#"))
    ]
    assert not relative, relative


def test_current_agent_and_demo_commands_match_the_cli() -> None:
    combined = "\n".join(path.read_text(encoding="utf-8") for path in _current_docs())
    assert "testence agent init" not in combined
    assert "testence agent status" not in combined
    assert "testence agent update" not in combined
    assert "testence agent install --project . --client codex" in combined
    assert "testence agent verify --project ." in combined
    assert "testence demo run --project testence-demo --json" in combined


def test_support_manifest_matches_package_and_ci_contract() -> None:
    support = json.loads((ROOT / "support.json").read_text(encoding="utf-8"))
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert support["schema"] == "testence/support/1"
    floor = support["dependency_floors"]["playwright"]
    assert f'"playwright>={floor},<2"' in pyproject
    assert f'"playwright=={floor}.0"' in workflow
    assert f'requires-python = "{support["python"]["requires"]}"' in pyproject
    assert 'python: ["3.10", "3.12"]' in workflow
    # Every OS matrix in CI (tests, visual clients) is the declared platform set, so
    # adding a runner without declaring it, or declaring one CI never runs, fails here.
    matrices = re.findall(r"^\s+os: \[([^\]]+)\]$", workflow, re.MULTILINE)
    assert len(matrices) >= 2
    for matrix in matrices:
        assert {item.strip() for item in matrix.split(",")} == set(support["platforms"]["ci"])
    assert set(support["platforms"]["ci"]) == {"ubuntu-latest", "windows-latest", "macos-latest"}
    for runner in support["platforms"]["ci"]:
        if runner != "ubuntu-latest":
            assert f"runs-on: {runner}\n" in workflow, f"no installed-wheel job on {runner}"


def test_release_version_is_consistent_across_package_and_public_manifests() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    project_version = re.search(r'^version = "([^"]+)"$', pyproject, re.MULTILINE)
    support = json.loads((ROOT / "support.json").read_text(encoding="utf-8"))
    skill_pack = json.loads(
        (ROOT / "src/testence/agent/skill-pack.json").read_text(encoding="utf-8")
    )

    assert project_version is not None
    assert project_version.group(1) == __version__ == support["version"] == "0.2.0"
    assert skill_pack["minimum_testence"] == __version__
    assert support["status"] == "stable-core"
    assert '"Development Status :: 5 - Production/Stable"' in pyproject


def test_mcp_registry_matches_pypi_release_and_ownership_marker() -> None:
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"<!-- mcp-name: {server['name']} -->" in readme.splitlines()
    (package,) = server["packages"]
    assert package["registryType"] == "pypi"
    assert package["identifier"] == "testence"
    assert package["version"] == server["version"] == __version__
    assert package["transport"]["type"] == "stdio"
    assert package["packageArguments"][0] == {"type": "positional", "value": "mcp"}


def test_skills_catalog_lists_each_bundled_skill_once() -> None:
    catalog = json.loads((ROOT / "skills.sh.json").read_text(encoding="utf-8"))
    agent = ROOT / "src/testence/agent"
    pack = json.loads((agent / "skill-pack.json").read_text(encoding="utf-8"))
    (directory,) = catalog["paths"]
    listed = [name for group in catalog["groupings"] for name in group["skills"]]
    assert sorted(listed) == sorted(skill["name"] for skill in pack["skills"])
    for skill in pack["skills"]:
        entry = ROOT / directory / skill["name"] / "SKILL.md"
        assert entry == agent / skill["path"] / "SKILL.md"
        assert entry.is_file()


def test_repository_plugins_share_the_bundled_skill_pack() -> None:
    agent = ROOT / "src/testence/agent"
    pack = json.loads((agent / "skill-pack.json").read_text(encoding="utf-8"))
    manifest = json.loads((agent / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "testence-skills"
    assert manifest["version"] == pack["version"]
    for path in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
        catalog = json.loads((ROOT / path).read_text(encoding="utf-8"))
        assert catalog["name"] == "testence"
        plugin = next(p for p in catalog["plugins"] if p["name"] == manifest["name"])
        if path.startswith(".claude-plugin"):
            assert ROOT / plugin["source"] == agent
            assert plugin["version"] == pack["version"]
        else:
            assert plugin["source"] == {"source": "local", "path": "./src/testence/agent"}


def test_publish_workflow_does_not_interpolate_manual_inputs_in_shell() -> None:
    workflow = (ROOT / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    run_blocks = "\n".join(
        block for block in re.findall(r"(?ms)^\s+run: \|\n(.*?)(?=^\s{6}\S|\Z)", workflow)
    )

    assert "${{ inputs." not in run_blocks
    assert "CANDIDATE_SHA: ${{ inputs.candidate_sha }}" in workflow
    assert "RELEASE_TAG: ${{ inputs.tag }}" in workflow


def test_documented_skill_pack_version_matches_the_shipped_pack() -> None:
    """The docs quoted a pack version two releases behind what `agent install` writes."""

    pack = json.loads((ROOT / "src/testence/agent/skill-pack.json").read_text(encoding="utf-8"))
    version = pack["version"]

    for relative in ("docs/en/agent-skills.md", "docs/ru/agent-skills.md"):
        text = (ROOT / relative).read_text(encoding="utf-8")
        quoted = re.findall(r"`testence/skill-pack/1`, (?:version|версия) `([^`]+)`", text)
        assert quoted == [version], f"{relative} documents {quoted}, pack ships {version}"


def _python_snippets() -> list[tuple[Path, str]]:
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*/*.md"))]
    return [
        (page, match.group(1))
        for page in pages
        for match in re.finditer(r"```python\n(.*?)```", page.read_text(encoding="utf-8"), re.S)
    ]


def test_every_python_snippet_in_the_docs_compiles_and_calls_verify_with_its_signature() -> None:
    """A snippet a reader copies must at least parse, and the low-level oracle takes
    ``(writer, test_id, name, ui_view, api_view)``: ``auth.md`` once showed it with
    four arguments, which raises TypeError (product review 2026-09-28)."""
    import ast

    snippets = _python_snippets()
    assert snippets
    for page, code in snippets:
        tree = ast.parse(code, filename=str(page))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "verify":
                    assert len(node.args) == 5, f"{page}: verify() needs five arguments"


def test_the_ci_page_shows_the_template_the_repository_runs() -> None:
    """``docs/{en,ru}/ci.md`` show ``docs/examples/github-actions.yml`` verbatim, and the
    repository's CI executes that file's steps against a ``testence init`` project."""
    template = (ROOT / "docs" / "examples" / "github-actions.yml").read_text(encoding="utf-8")
    for language in ("en", "ru"):
        page = (ROOT / "docs" / language / "ci.md").read_text(encoding="utf-8")
        assert f"```yaml\n{template}```" in page, language
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "scripts/run_ci_template.py --template docs/examples/github-actions.yml" in workflow
