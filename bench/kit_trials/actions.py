"""Accept only a small, single-purpose subset of action calls. Never eval model text."""

import ast

METHODS = {
    "koobiq.select": ("choose", 1),
    "koobiq.checkbox": ("check", 0),
    "mui.autocomplete": ("choose", 1),
    "antd.table": ("click", 2),
    "vue.teleport": ("click", 1),
    "angular_material.select": ("choose", 1),
}


def string(node):
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and 0 < len(node.value) <= 256
    )


def target(node):
    if not (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "Target"
        and len(node.args) == 2
        and all(map(string, node.args))
        and node.args[0].value in {"role", "css", "text", "label"}
    ):
        return False
    for kw in node.keywords:
        if kw.arg == "within" and target(kw.value):
            continue
        if kw.arg == "name" and string(kw.value):
            continue
        if kw.arg == "exact" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
            continue
        return False
    return True


def allowed(call, assisted):
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute) or call.keywords:
        return False
    if ast.unparse(call.func) == "ex.click":
        return len(call.args) == 1 and target(call.args[0])
    factory = call.func.value
    if not isinstance(factory, ast.Call) or len(factory.args) != 2:
        return False
    name = ast.unparse(factory.func)
    if name not in METHODS or not (assisted or name.startswith("koobiq.")):
        return False
    if (
        not isinstance(factory.args[0], ast.Name)
        or factory.args[0].id != "ex"
        or not string(factory.args[1])
    ):
        return False
    for kw in factory.keywords:
        if not (
            name == "koobiq.select"
            and kw.arg == "required"
            and isinstance(kw.value, ast.Constant)
            and type(kw.value.value) is bool
        ):
            return False
    method, n = METHODS[name]
    return call.func.attr == method and len(call.args) == n and all(map(string, call.args))


def validate(lines, assisted=True):
    if not isinstance(lines, list) or not 1 <= len(lines) <= 2:
        raise ValueError("one or two action statements required")
    result = []
    for line in lines:
        if not isinstance(line, str) or len(line) > 1024:
            raise ValueError("invalid action length")
        call = ast.parse(line.strip(), mode="eval").body
        if not allowed(call, assisted):
            raise ValueError("unsupported action")
        result.append(ast.unparse(call))
    if len(result) == 2 and (
        result[0] == result[1]
        or not all(s.startswith("ex.click(") for s in result)
        or not result[1].startswith("ex.click(Target('role', 'option',")
    ):
        raise ValueError("only distinct trigger and option clicks may be paired")
    return result
