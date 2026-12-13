"""Counting fake model client used only to prove the matching path never calls it."""
from __future__ import annotations


class FakeLLM:
    def __init__(self) -> None:
        self.calls = 0
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.calls += 1
        self.prompts.append(prompt)
        return "王总 13800138000"
