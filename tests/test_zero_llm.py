"""AC4: the matching path makes zero model calls and imports no model client."""
from __future__ import annotations

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BANNED_ROOTS = {
    "openai",
    "anthropic",
    "google",
    "langchain",
    "llama_index",
    "litellm",
    "cohere",
    "transformers",
    "sentence_transformers",
    "ollama",
    "mistralai",
}
BANNED_MODULES = {"sai.llm"}
ENTRY_MODULES = ("sai/minutes/match.py", "sai/minutes/rules.py")


def _match(client, headers, seeded, refs):
    return client.post(
        "/api/sai/visits/" + str(seeded["visit"]) + "/minutes/" + str(seeded["minute"]) + "/match-contacts",
        json={"person_refs": refs},
        headers=headers,
    )


def _resolve(module: str) -> Path | None:
    base = PROJECT_ROOT.joinpath(*module.split("."))
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    if (base / "__init__.py").is_file():
        return base / "__init__.py"
    return None


def _imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                names.append(module)
                names.extend(module + "." + alias.name for alias in node.names)
    return names


def _transitive_imports(entry: Path) -> set[str]:
    seen_paths: set[Path] = set()
    collected: set[str] = set()
    pending = [entry]
    while pending:
        path = pending.pop()
        if path in seen_paths:
            continue
        seen_paths.add(path)
        for name in _imported_modules(path):
            collected.add(name)
            if name.startswith("sai."):
                resolved = _resolve(name)
                if resolved is not None:
                    pending.append(resolved)
    return collected


def _import_chain() -> set[str]:
    modules: set[str] = set()
    for relative in ENTRY_MODULES:
        modules |= _transitive_imports(PROJECT_ROOT / relative)
    return modules


def test_matched_path_makes_zero_model_calls(client, headers, seeded, fake_llm):
    response = _match(client, headers, seeded, ["p1"])
    assert response.status_code == 200
    assert response.json()["items"][0]["match_status"] == "matched"
    assert fake_llm.calls == 0


def test_ambiguous_path_makes_zero_model_calls(client, headers, seeded, fake_llm):
    response = _match(client, headers, seeded, ["p2"])
    assert response.status_code == 200
    assert response.json()["items"][0]["match_status"] == "ambiguous"
    assert fake_llm.calls == 0


def test_not_found_path_makes_zero_model_calls(client, headers, seeded, fake_llm):
    response = _match(client, headers, seeded, ["p4"])
    assert response.status_code == 200
    assert response.json()["items"][0]["match_status"] == "not_found"
    assert fake_llm.calls == 0


def test_counter_catches_a_call_if_one_were_made(client, headers, seeded, fake_llm):
    """Guard the guard: the injected fake really does count when invoked."""
    fake_llm.complete("probe")
    assert fake_llm.calls == 1
    _match(client, headers, seeded, ["p1", "p2", "p4"])
    assert fake_llm.calls == 1


def test_match_module_chain_imports_no_model_client():
    imported = _import_chain()
    roots = {name.split(".")[0] for name in imported}
    assert roots & BANNED_ROOTS == set()
    assert {name for name in imported if name in BANNED_MODULES} == set()
    assert not any(name.startswith("sai.llm") for name in imported)


def test_match_module_source_mentions_no_model_sdk():
    source = (PROJECT_ROOT / "sai/minutes/match.py").read_text(encoding="utf-8").lower()
    for marker in BANNED_ROOTS:
        assert marker not in source

