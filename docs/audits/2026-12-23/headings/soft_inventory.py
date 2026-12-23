"""Find direct verify calls in soft groups for human review, without importing tests."""

import ast
import json
import sys
from pathlib import Path


def receiver(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (base := receiver(node.value)):
        return base + "." + node.attr
    return None


class Inventory(ast.NodeVisitor):
    def __init__(self):
        self.stack = {}
        self.review = []

    def visit_With(self, node):
        previous = self.stack.copy()
        for item in node.items:
            context = item.context_expr
            self.visit(context)
            if not isinstance(context, ast.Call) or not isinstance(context.func, ast.Attribute):
                continue
            owner = receiver(context.func.value)
            if not owner:
                continue
            if context.func.attr == "soft":
                self.stack[owner] = node.lineno
            elif context.func.attr == "step" and any(
                k.arg == "check" and isinstance(k.value, ast.Constant) and k.value.value is True
                for k in context.keywords
            ):
                self.stack.pop(owner, None)
        for statement in node.body:
            self.visit(statement)
        self.stack = previous

    visit_AsyncWith = visit_With

    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "verify":
            owner = receiver(node.func.value)
            if owner in self.stack and not any(
                k.arg == "collect" and isinstance(k.value, ast.Constant) and k.value.value is True
                for k in node.keywords
            ):
                self.review.append([self.stack[owner], node.lineno])
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        previous, self.stack = self.stack, {}
        for statement in node.body:
            self.visit(statement)
        self.stack = previous

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass  # the body may execute elsewhere


def scan(source):
    inspector = Inventory()
    inspector.visit(ast.parse(source))
    return inspector.review


def controls():
    samples = [
        ("with ex.soft('s'): ex.verify()", [[1, 1]]),
        ("with ex.soft('s'): ex.verify(collect=True)", []),
        ("with ex.soft('s'): ex.verify(collect=1)", [[1, 1]]),
        ("with ex.soft('s'): ex.verify(collect=mode)", [[1, 1]]),
        ("with ex.soft('s'): ui.verify(ex)", []),
        ("with ex.soft('s'): other.verify()", []),
        ("ex.verify()", []),
        ("with ex.soft('s'), ex.step('v', check=True): ex.verify()", []),
        ("with ex.soft('s'), ex.step('v', check=1): ex.verify()", [[1, 1]]),
        ("with ex.step('v', check=True), ex.soft('s'): ex.verify()", [[1, 1]]),
        ("with ex.soft('s'), other.step('v', check=True): ex.verify()", [[1, 1]]),
        ("with self.ex.soft('s'):\n for k in keys: self.ex.verify()", [[1, 2]]),
        ("with ex.soft('s'):\n def later(): ex.verify()", []),
        ("with ex.soft('s'):\n check=lambda: ex.verify()", []),
        ("with ex.soft('s'):\n with ex.step('v', check=True): ex.verify()\n ex.verify()", [[1, 3]]),
        ("with ex.soft('s'):\n with ex.step('v', check=False): ex.verify()", [[1, 2]]),
        ("with ex.soft('s'):\n if active: ex.verify()\nex.verify()", [[1, 2]]),
    ]
    for i, (source, expected) in enumerate(samples):
        if scan(source) != expected:
            raise ValueError("unexpected finding in control", i)
    return len(samples)


if __name__ == "__main__":
    files = sorted(Path(sys.argv[1]).glob("*.py"))
    if not files:
        raise ValueError("no modules found")
    findings = {f.name: hits for f in files if (hits := scan(f.read_text(encoding="utf-8-sig")))}
    print(
        json.dumps(
            {
                "controls": controls(),
                "files": len(files),
                "groups": len(
                    {(name, start) for name, hits in findings.items() for start, _ in hits}
                ),
                "calls": sum(map(len, findings.values())),
                "review": findings,
            }
        )
    )
