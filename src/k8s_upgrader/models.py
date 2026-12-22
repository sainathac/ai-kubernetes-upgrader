"""Pydantic models for evidence, command results, and findings."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CommandResult(BaseModel):
    name: str
    command: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


class Finding(BaseModel):
    severity: str  # CRITICAL | WARNING | INFO
    area: str  # APIs | CRDs | Controllers | ...
    namespace: str = ""
    object: str = ""
    kind: str = ""
    api_version: str = ""
    detail: str = ""
    remediation: str = ""
    classification: str = "Verified Issues"


class Evidence(BaseModel):
    source_version: str
    target_version: str
    context: str = ""
    commands: list[CommandResult] = Field(default_factory=list)
    collection_errors: list[str] = Field(default_factory=list)

    def get(self, name: str) -> CommandResult | None:
        for c in self.commands:
            if c.name == name:
                return c
        return None

    def stdout(self, name: str) -> str:
        c = self.get(name)
        return c.stdout if c and c.ok else ""
