"""Check straightforward client lifecycle mistakes without executing generated code.

Detect invalid client reuse and requests that bypass required FastAPI startup.
"""

import ast

from core.v1.services.build.schemas import ProjectFile

_REQUESTS = {"get", "post", "put", "patch", "delete", "request", "send"}


def client_issues(file: ProjectFile, *, lifespan: bool = False) -> list[str]:
    """Inspect only direct imports, simple local bindings and top-level with blocks."""
    if not file.path.endswith(".py") or not (
        "httpx" in file.content or (lifespan and "TestClient" in file.content)
    ):
        return []
    try:
        tree = ast.parse(file.content, filename=file.path)
    except SyntaxError:
        return []  # The normal source checks report syntax errors.
    factories = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if node.module == "httpx" and alias.name == "Client":
                    factories[alias.asname or alias.name] = "httpx"
                if (
                    lifespan
                    and node.module in {"fastapi.testclient", "starlette.testclient"}
                    and alias.name == "TestClient"
                ):
                    factories[alias.asname or alias.name] = "fastapi"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "httpx":
                    factories[(alias.asname or alias.name) + ".Client"] = "httpx"

    def kind(node: ast.expr | None) -> str | None:
        """Identify a test client constructor through its import alias."""
        if not isinstance(node, ast.Call):
            return None
        if isinstance(node.func, ast.Name):
            return factories.get(node.func.id)
        if isinstance(node.func, ast.Attribute) and isinstance(
            node.func.value, ast.Name
        ):
            return factories.get(f"{node.func.value.id}.{node.func.attr}")
        return None

    issues = []
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        bindings: dict[str, str] = {}
        for statement in fn.body:
            if isinstance(statement, ast.With):
                for item in statement.items:
                    expr = item.context_expr
                    state = (
                        bindings.get(expr.id)
                        if isinstance(expr, ast.Name)
                        else kind(expr)
                    )
                    if state in {"closed", "opened"}:
                        issues.append(
                            f"{file.path}:{statement.lineno}: HTTP client reused. "
                            "Enter its context before the first request and yield it "
                            "from a context manager, or create a fresh client."
                        )
                    if state and isinstance(expr, ast.Name):
                        bindings[expr.id] = "closed"
                continue
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
                target = statement.targets[0]
            elif isinstance(statement, ast.AnnAssign):
                target = statement.target
            else:
                target = None
            if isinstance(target, ast.Name):
                name = target.id
                bindings.pop(name, None)
                if client := kind(statement.value):
                    bindings[name] = client
            if isinstance(statement, (ast.If, ast.Try, ast.For, ast.While)):
                # Branches may rebind or enter a client. Leave those to the runner.
                bindings.clear()
                continue
            for call in ast.walk(statement):
                if not isinstance(call, ast.Call) or not isinstance(
                    call.func, ast.Attribute
                ):
                    continue
                if not isinstance(call.func.value, ast.Name):
                    continue
                name = call.func.value.id
                if call.func.attr in {"__enter__", "wait_startup"}:
                    bindings.pop(name, None)
                elif call.func.attr in _REQUESTS and bindings.get(name) == "httpx":
                    bindings[name] = "opened"
                elif call.func.attr in _REQUESTS and bindings.get(name) == "fastapi":
                    issues.append(
                        f"{file.path}:{call.lineno}: Use 'with {name}:' before "
                        "TestClient requests so FastAPI lifespan startup runs."
                    )
                    bindings.pop(name)
        # The common sign-in helper returns a client it has already used.
        # Track that state when a later test enters the returned client.
        last = fn.body[-1]
        if isinstance(last, ast.Return) and not fn.decorator_list:
            returned = last.value
            if isinstance(returned, ast.Name):
                client = bindings.get(returned.id)
            else:
                client = kind(returned)
            if client:
                factories[fn.name] = client
    return issues
