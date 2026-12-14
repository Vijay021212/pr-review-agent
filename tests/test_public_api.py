"""The public API (FR-24, design 12.1): what `pr_review_agent` exports, documented, and
changed only with a new version (#30).

The record in `tests/public_api.json` holds, for each version, every exported function's
signature, every exported exception's bases and the fields of every result type the
exports reach. It's written once per version. When the public API changes, bump the
version (Semantic Versioning: a new major version for an incompatible change) and record
the new API under it:

    uv run python -c "from tests.test_public_api import record; record()"
"""

from __future__ import annotations

import inspect
import json
import re
import types
import typing
from pathlib import Path
from typing import Any

from pydantic import BaseModel

import pr_review_agent
from pr_review_agent import __version__

RECORD = Path(__file__).with_name("public_api.json")
API_DOCS = Path(__file__).parents[1] / "docs" / "api.md"


def public_api() -> dict[str, Any]:
    """The public API as data: names, signatures, bases and the fields of every result type."""
    api: dict[str, Any] = {}
    models: list[type[BaseModel]] = []
    for name in sorted(pr_review_agent.__all__):
        value = getattr(pr_review_agent, name)
        if name == "__version__":
            continue
        if inspect.isfunction(value):
            api[name] = f"def {name}{inspect.signature(value)}"
        elif isinstance(value, type) and issubclass(value, BaseModel):
            models.append(value)
        elif isinstance(value, type) and issubclass(value, Exception):
            api[name] = f"exception({', '.join(base.__name__ for base in value.__bases__)})"
    seen: set[type[BaseModel]] = set()
    while models:
        model = models.pop()
        if model in seen:
            continue
        seen.add(model)
        fields = {}
        for field, info in model.model_fields.items():
            fields[field] = _shown(info.annotation)
            models += [found for found in _models_in(info.annotation) if found not in seen]
        api[f"{model.__module__}.{model.__qualname__}"] = fields
    return dict(sorted(api.items()))


def _models_in(annotation: Any) -> list[type[BaseModel]]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [found for arg in typing.get_args(annotation) for found in _models_in(arg)]


def _shown(annotation: Any) -> str:
    """A type as text, the same on every run, computer and supported Python version: a
    class by its public module, as Python 3.13 moved `Path` to `pathlib._local`."""
    if isinstance(annotation, type) and not isinstance(annotation, types.GenericAlias):
        module = ".".join(part for part in annotation.__module__.split(".") if part[0] != "_")
        return f"{module}.{annotation.__qualname__}".removeprefix("builtins.")
    return re.sub(r" at 0x[0-9a-f]+", "", str(annotation)).replace("typing.", "")


def record() -> None:
    """Write the current public API under the current version."""
    recorded = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.is_file() else {}
    recorded[__version__] = public_api()
    RECORD.write_text(json.dumps(recorded, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_the_public_api_changes_only_with_the_version() -> None:
    recorded = json.loads(RECORD.read_text(encoding="utf-8"))
    assert __version__ in recorded, (
        f"No public API is recorded for version {__version__}: record it (see this module)."
    )
    assert recorded[__version__] == public_api(), (
        f"The public API changed, but the version is still {__version__}: bump the version "
        "(a new major version for an incompatible change) and record the new API under it."
    )


def test_every_public_name_is_documented_with_an_example() -> None:
    docs = API_DOCS.read_text(encoding="utf-8")
    examples = "\n".join(re.findall(r"```python\n(.*?)```", docs, flags=re.DOTALL))
    for name in pr_review_agent.__all__:
        assert f"### `{name}`" in docs, f"docs/api.md has no section for {name}"
        assert name in examples, f"docs/api.md has no example that uses {name}"
