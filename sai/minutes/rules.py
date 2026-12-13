"""Pure, deterministic three-level matching rules.

This module has no model client, no network and no database access. It only
compares already-restored names, titles and aliases with candidate contacts,
so the matching path stays auditable and testable in isolation.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    contact_id: uuid.UUID
    name: str
    title: str
    enterprise_id: uuid.UUID | None
    enterprise_name: str | None
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class MatchResult:
    status: str
    rule: str | None
    candidates: tuple[Candidate, ...] = ()


RULES = ("name_title", "title_unique", "alias")


def _dedupe(candidates: list[Candidate]) -> list[Candidate]:
    seen: set[uuid.UUID] = set()
    unique: list[Candidate] = []
    for candidate in candidates:
        if candidate.contact_id in seen:
            continue
        seen.add(candidate.contact_id)
        unique.append(candidate)
    return unique


def _result(candidates: list[Candidate], rule: str) -> MatchResult:
    unique = _dedupe(candidates)
    status = "matched" if len(unique) == 1 else "ambiguous"
    return MatchResult(status=status, rule=rule, candidates=tuple(unique))


def match_person(
    restored_name: str | None,
    title_hint: str | None,
    restored_aliases: list[str] | None,
    candidates: list[Candidate],
) -> MatchResult:
    """Apply level 1 then 2 then 3, stopping at the first level with candidates.

    Level 1: name AND title both equal.
    Level 2: the title is unique inside the candidate scope.
    Level 3: any restored alias equals a candidate alias.
    """
    name = (restored_name or "").strip()
    title = (title_hint or "").strip()
    aliases = {a.strip() for a in (restored_aliases or []) if a and a.strip()}

    if name and title:
        level1 = [c for c in candidates if c.name == name and c.title == title]
        if level1:
            return _result(level1, RULES[0])

    if title:
        level2 = [c for c in candidates if c.title == title]
        if level2:
            return _result(level2, RULES[1])

    if aliases:
        level3 = [c for c in candidates if aliases.intersection(c.aliases)]
        if level3:
            return _result(level3, RULES[2])

    return MatchResult(status="not_found", rule=None, candidates=())
