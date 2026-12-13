"""Model client port.

The matching path is forbidden to use it; it exists so a counting fake can be
injected in tests and prove the call count stays at zero.
"""
from __future__ import annotations

from typing import Protocol


class LlmClient(Protocol):
    def complete(self, prompt: str) -> str: ...


def get_llm() -> LlmClient:
    raise RuntimeError("no model client is wired into this slice")
