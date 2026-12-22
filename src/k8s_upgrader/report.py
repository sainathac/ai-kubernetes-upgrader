"""Prompt assembly, LLM call, section validation, report writing."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .llm import LLMError, call_llm
from .models import Evidence, Finding

PROMPT_PATH = Path(__file__).parent.parent.parent / "prompts" / "assessment-prompt.md"
REQUIRED_HEADERS = ["UPGRADE DECISION", "READINESS SCORE", "CONFIDENCE"]


def load_prompt() -> str:
    return PROMPT_PATH.read_text()


def assemble_messages(evidence: Evidence, findings: list[Finding]) -> list[dict]:
    system = load_prompt().replace("<SOURCE_VERSION>", evidence.source_version).replace(
        "<TARGET_VERSION>", evidence.target_version
    )
    findings_block = (
        json.dumps([f.model_dump() for f in findings], indent=2) if findings else "[]"
    )
    user = (
        f"SOURCE_VERSION={evidence.source_version}\n"
        f"TARGET_VERSION={evidence.target_version}\n\n"
        "## Verified deterministic findings (facts — treat as ground truth)\n"
        f"{findings_block}\n\n"
        "## Cluster evidence (collected via kubectl; errors are recorded, not missing)\n"
        "<<<EVIDENCE\n"
        f"{_evidence_text(evidence)}\n"
        "EVIDENCE>>>\n\n"
        "Produce the full assessment report in the mandated format."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _evidence_text(evidence: Evidence) -> str:
    from .collector import compact_for_llm

    return compact_for_llm(evidence)


def validate_report(text: str) -> list[str]:
    """Return list of validation errors (empty = valid)."""
    errors = []
    for header in REQUIRED_HEADERS:
        if header not in text.upper():
            errors.append(f"missing required section: {header}")
    m = re.search(r"READINESS SCORE:\s*(\d{1,3})", text, re.IGNORECASE)
    if m and not (0 <= int(m.group(1)) <= 100):
        errors.append(f"readiness score out of range: {m.group(1)}")
    m = re.search(r"CONFIDENCE:\s*(\d{1,3})", text, re.IGNORECASE)
    if m and not (0 <= int(m.group(1)) <= 100):
        errors.append(f"confidence score out of range: {m.group(1)}")
    return errors


def generate_report(evidence: Evidence, findings: list[Finding], out_dir: Path) -> str:
    messages = assemble_messages(evidence, findings)
    reply = call_llm(messages)

    errors = validate_report(reply)
    if errors:
        (out_dir / "llm_raw_reply.txt").write_text(reply)
        raise LLMError("invalid LLM reply: " + "; ".join(errors))

    return reply
