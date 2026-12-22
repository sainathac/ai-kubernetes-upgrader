"""CRD version/conversion fact extraction (deterministic)."""

from __future__ import annotations

import yaml

from .models import Evidence, Finding


def analyze(evidence: Evidence) -> list[Finding]:
    text = evidence.stdout("crds-yaml")
    if not text.strip():
        if evidence.get("crds-yaml") and not evidence.get("crds-yaml").ok:
            return [
                Finding(
                    severity="INFO",
                    area="CRDs",
                    detail="CRD listing unavailable (kubectl get crd failed); CRD compatibility unverified.",
                    classification="Unknown Risks",
                )
            ]
        return []

    findings: list[Finding] = []
    try:
        docs = list(yaml.safe_load_all(text))
    except yaml.YAMLError:
        return [
            Finding(
                severity="WARNING",
                area="CRDs",
                detail="CRD yaml output unparseable; CRD compatibility unverified.",
                classification="Unknown Risks",
            )
        ]

    for doc in docs:
        if not isinstance(doc, dict) or doc.get("kind") != "CustomResourceDefinition":
            continue
        name = (doc.get("metadata") or {}).get("name", "?")
        spec = doc.get("spec") or {}
        versions = spec.get("versions") or []
        storage = [v for v in versions if v.get("storage")]
        served = [v.get("name") for v in versions if v.get("served")]
        conversion = spec.get("conversion") or {}
        strategy = conversion.get("strategy", "None")

        if not storage:
            findings.append(
                Finding(
                    severity="WARNING",
                    area="CRDs",
                    object=name,
                    kind="CustomResourceDefinition",
                    detail=f"CRD {name} has no storage version marked.",
                    remediation="Set spec.versions[].storage=true on exactly one version.",
                    classification="Probable Issues",
                )
            )
        if strategy == "Webhook":
            findings.append(
                Finding(
                    severity="INFO",
                    area="CRDs",
                    object=name,
                    kind="CustomResourceDefinition",
                    detail=f"CRD {name} uses a conversion webhook (strategy=Webhook); "
                    "webhook must remain reachable across the upgrade.",
                    remediation="Verify the conversion webhook deployment is upgraded first if needed.",
                    classification="Probable Issues",
                )
            )
        if len(versions) > 1:
            findings.append(
                Finding(
                    severity="INFO",
                    area="CRDs",
                    object=name,
                    kind="CustomResourceDefinition",
                    detail=f"CRD {name} serves versions {served}, storage={storage[0]['name'] if storage else '?'}.",
                    classification="Verified Issues",
                )
            )
    return findings
