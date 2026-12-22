"""kubectl evidence collector: runs the prompt's command set, records failures."""

from __future__ import annotations

import shutil
import subprocess

from .models import CommandResult, Evidence

# Prompt-enumerated commands + storage/network extras + removed-API-prone kinds.
COMMANDS: list[tuple[str, list[str]]] = [
    ("version", ["version"]),
    ("cluster-info", ["cluster-info"]),
    ("nodes-wide", ["get", "nodes", "-o", "wide"]),
    ("namespaces", ["get", "ns"]),
    ("api-resources", ["api-resources"]),
    ("apiservices", ["get", "apiservices"]),
    ("all", ["get", "all", "-A"]),
    ("deployments", ["get", "deploy", "-A", "-o", "yaml"]),
    ("statefulsets", ["get", "sts", "-A", "-o", "yaml"]),
    ("daemonsets", ["get", "ds", "-A", "-o", "yaml"]),
    ("jobs", ["get", "jobs", "-A", "-o", "yaml"]),
    ("cronjobs", ["get", "cronjobs", "-A", "-o", "yaml"]),
    ("crds", ["get", "crd"]),
    ("crds-yaml", ["get", "crd", "-o", "yaml"]),
    ("validatingwebhooks", ["get", "validatingwebhookconfigurations", "-o", "yaml"]),
    ("mutatingwebhooks", ["get", "mutatingwebhookconfigurations", "-o", "yaml"]),
    ("nodes-yaml", ["get", "nodes", "-o", "yaml"]),
    ("top-nodes", ["top", "nodes"]),
    ("top-pods", ["top", "pods", "-A"]),
    ("storageclasses", ["get", "sc", "-o", "yaml"]),
    ("persistentvolumes", ["get", "pv", "-o", "yaml"]),
    ("persistentvolumeclaims", ["get", "pvc", "-A", "-o", "yaml"]),
    ("networkpolicies", ["get", "netpol", "-A", "-o", "yaml"]),
    ("ingresses", ["get", "ingress", "-A", "-o", "yaml"]),
    ("hpas", ["get", "hpa", "-A", "-o", "yaml"]),
    ("pdbs", ["get", "pdb", "-A", "-o", "yaml"]),
    # Removed-API-prone kinds: each fails cleanly if the API is gone.
    ("psp", ["get", "psp", "-A", "-o", "yaml"]),
    ("priorityclasses", ["get", "priorityclass", "-o", "yaml"]),
    ("runtimeclasses", ["get", "runtimeclass", "-o", "yaml"]),
    ("endpointslices", ["get", "endpointslice", "-A", "-o", "yaml"]),
    ("leases", ["get", "lease", "-A", "-o", "yaml"]),
    ("csrs", ["get", "csr", "-o", "yaml"]),
]

# Failures that mean "cluster unusable" (exit 2), not merely missing evidence.
FATAL_COMMANDS = {"version", "cluster-info"}


def run_command(name: str, args: list[str], context: str | None = None) -> CommandResult:
    cmd = ["kubectl"]
    if context:
        cmd += ["--context", context]
    cmd += args
    try:
        proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=60)
        return CommandResult(
            name=name,
            command=" ".join(cmd),
            exit_code=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
    except FileNotFoundError:
        return CommandResult(name=name, command=" ".join(cmd), exit_code=127, stderr="kubectl not found")
    except subprocess.TimeoutExpired:
        return CommandResult(name=name, command=" ".join(cmd), exit_code=124, stderr="timeout after 60s")


def collect(source_version: str, target_version: str, context: str | None = None) -> Evidence:
    if not shutil.which("kubectl"):
        raise RuntimeError("kubectl not found on PATH")

    evidence = Evidence(source_version=source_version, target_version=target_version, context=context or "")
    fatal_seen = False

    for name, args in COMMANDS:
        result = run_command(name, args, context)
        evidence.commands.append(result)
        if not result.ok:
            evidence.collection_errors.append(f"{name}: exit {result.exit_code} — {result.stderr.strip()[:200]}")
            if name in FATAL_COMMANDS:
                fatal_seen = True

    if fatal_seen:
        # version or cluster-info failed → cluster unreachable
        reachable = any(
            c.name in FATAL_COMMANDS and c.ok for c in evidence.commands
        )
        if not reachable:
            raise RuntimeError("cluster unreachable: kubectl version/cluster-info failed")

    return evidence


def compact_for_llm(evidence: Evidence, max_lines: int = 80) -> str:
    """Deterministic compaction: cap each command's stdout at max_lines."""
    parts: list[str] = []
    for c in evidence.commands:
        header = f"### {c.name} (exit {c.exit_code})"
        if not c.ok:
            parts.append(f"{header}\nERROR: {c.stderr.strip()[:500]}")
            continue
        lines = c.stdout.splitlines()
        if len(lines) > max_lines:
            body = "\n".join(lines[:max_lines]) + f"\n... [{len(lines) - max_lines} more lines truncated]"
        else:
            body = c.stdout
        parts.append(f"{header}\n{body}")
    if evidence.collection_errors:
        parts.append("### collection_errors\n" + "\n".join(evidence.collection_errors))
    return "\n\n".join(parts)
