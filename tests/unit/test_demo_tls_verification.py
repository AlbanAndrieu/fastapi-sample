"""Regression: demo requests must not disable verification."""
import ast
from pathlib import Path


def test_demo_requests_verify_certificates():
    source = Path(__file__).resolve().parents[2] / "nabla/api/demo/integration.py"
    tree = ast.parse(source.read_text())
    requests = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "requests" and node.func.attr == "request"]
    assert len(requests) == 3
    for call in requests:
        for keyword in call.keywords:
            if keyword.arg == "verify":
                assert isinstance(keyword.value, ast.Constant)
                assert keyword.value.value is True
