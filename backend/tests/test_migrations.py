from __future__ import annotations

import ast
from pathlib import Path


MIGRATION_VERSION_LIMIT = 32


def _literal_assignment(module: ast.Module, name: str) -> str | None:
    for node in module.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            continue
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return node.value.value
    return None


def test_migration_revision_ids_fit_alembic_version_table() -> None:
    versions_dir = Path(__file__).resolve().parents[1] / "migrations" / "versions"
    for path in versions_dir.glob("*.py"):
        module = ast.parse(path.read_text(encoding="utf-8"))
        for name in ("revision", "down_revision"):
            value = _literal_assignment(module, name)
            if value is None:
                continue
            assert len(value) <= MIGRATION_VERSION_LIMIT, f"{path.name} {name} is too long: {value}"
