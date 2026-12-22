"""Resource-pressure summary from kubectl top (best-effort)."""

from __future__ import annotations

from .models import Evidence, Finding


def analyze(evidence: Evidence) -> list[Finding]:
    findings: list[Finding] = []
    top_nodes = evidence.get("top-nodes")
    top_pods = evidence.get("top-pods")

    if top_nodes and not top_nodes.ok:
        findings.append(
            Finding(
                severity="INFO",
                area="Nodes",
                detail="kubectl top nodes failed (metrics-server likely absent); "
                "resource pressure could not be verified.",
                classification="Unknown Risks",
            )
        )
    if top_pods and not top_pods.ok:
        findings.append(
            Finding(
                severity="INFO",
                area="Nodes",
                detail="kubectl top pods failed; pod-level pressure could not be verified.",
                classification="Unknown Risks",
            )
        )
    return findings
