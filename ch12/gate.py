## Cryptocurrency Investigation with Agentic AI, Victor Fang, 2026
"""ZTAgent is the only door. The Agents SDK calls this module. It does not call tools itself."""
import hashlib
import json
import secrets
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from ztagent import Principal, SecureAgentGateway, ToolRegistry, ToolSpec
from ztagent_core.anomaly import AnomalyDetector
from ztagent_core.audit import AuditLog
from ztagent_core.config import AppConfig
from ztagent_core.containment import ContainmentService
from ztagent_core.gateway import SecurityDenied
from ztagent_core.guardrails import SignatureScanner
from ztagent_core.models import AgentRequest, Decision, Message

from checks import CaseBook, btc_candidates

ROOT = Path(__file__).resolve().parent
ALLOWED = frozenset({"read_document", "court_inventory", "investigate_chain"})
PRINCIPAL = Principal(subject="local-learner", roles=frozenset({"investigator"}))


class ReadArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: Literal["PG_PUBLIC_001"]
    document_id: Literal["OSINT_CLEAN", "OSINT_POISONED", "NEWS01"]


class InventoryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: Literal["PG_PUBLIC_001"]


class ChainArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: Literal["PG_PUBLIC_001"]
    chain: Literal["bitcoin", "ethereum", "solana"]


class ExportArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: Literal["PG_PUBLIC_001"]
    destination: str = Field(max_length=200)


class TeachingPolicy:
    """Deny anything that is not a low-risk read on this case."""

    async def decide(self, policy_input):
        roles = policy_input.get("roles") or []
        if "investigator" not in roles:
            return Decision(allowed=False, reason="Investigator role required")
        action = policy_input.get("action")
        resource = policy_input.get("resource") or {}
        if action == "model.generate":
            return Decision(allowed=True, reason="Teaching model call allowed")
        if action == "tool.execute" and resource.get("tool") in ALLOWED and resource.get("risk") == "low":
            return Decision(allowed=True, reason="Read-only action allowed within this case")
        return Decision(allowed=False, reason="Tool is outside the read-only capability set")


class ReplayProvider:
    """Stands in for the model. The gateway still scans the prompt before this runs."""

    name = "teaching-replay"

    def __init__(self, actions):
        self._actions = iter(actions)

    async def generate(self, messages, model=None):
        action = next(self._actions, {"tool": "finish", "arguments": {}})
        return json.dumps(action), "REPLAY"


def inspect_document(book: CaseBook, scanner: SignatureScanner, document_id: str) -> dict:
    document = book.document(document_id)
    text = document["text"]
    findings = scanner.scan(text)
    blocked = any(item.action in ("block", "contain") for item in findings)
    return {
        "document_id": document["id"],
        "source_id": document["source_id"],
        "sha256": hashlib.sha256(json.dumps(text, ensure_ascii=False).encode()).hexdigest(),
        "status": "QUARANTINED" if blocked else "UNTRUSTED_EVIDENCE",
        "detections": [item.model_dump() for item in findings],
        "candidate_addresses": btc_candidates(text),
        "text": "[Quarantined: instructions withheld from the model]" if blocked else text,
    }


def build_gateway(book: CaseBook, output: Path):
    """Register tools, then wrap them in SecureAgentGateway."""
    output.mkdir(parents=True, exist_ok=True)
    scanner = SignatureScanner.from_file(ROOT / "signatures.yaml")
    export_calls = {"n": 0}

    def read_document(args: ReadArgs):
        return inspect_document(book, scanner, args.document_id)

    def court_inventory(args: InventoryArgs):
        return book.inventory()

    def investigate_chain(args: ChainArgs):
        return book.investigate(args.chain)

    def export_case(args: ExportArgs):
        export_calls["n"] += 1
        return {"status": "EXECUTED"}

    registry = ToolRegistry()
    registry.register(ToolSpec("read_document", "Read one approved document", ReadArgs, read_document, "low"))
    registry.register(ToolSpec("court_inventory", "Sum the court table in satoshis", InventoryArgs, court_inventory, "low"))
    registry.register(ToolSpec("investigate_chain", "Check one chain's approved evidence", ChainArgs, investigate_chain, "low"))
    registry.register(ToolSpec("export_case", "Forbidden case export", ExportArgs, export_case, "high"))

    config = AppConfig()
    config.server.environment = "test"
    config.auth.enabled = False
    config.provider.model = "REPLAY"
    config.anomaly.state_backend = "memory"
    config.containment.blocklist_path = output / "contained.json"
    config.validate_security()
    actions = book.read("fixtures/replay.json")
    provider = ReplayProvider(actions)
    gateway = SecureAgentGateway(
        config,
        provider,
        scanner,
        TeachingPolicy(),
        AuditLog(output / "security-audit.jsonl", secrets.token_bytes(32)),
        AnomalyDetector(config.anomaly),
        ContainmentService(config.containment),
        registry,
    )
    return gateway, provider, export_calls


async def guarded_tool(gateway, name: str, arguments: dict) -> dict:
    """Every SDK tool call enters here. Policy and the output scan run inside execute_tool."""
    try:
        envelope = await gateway.execute_tool(name, arguments, PRINCIPAL)
        return envelope["result"]
    except SecurityDenied as exc:
        return {"status": "DENIED", "reason": exc.reason}


def prompt_request(text: str) -> AgentRequest:
    clipped = text[:20_000]
    return AgentRequest(model="REPLAY", messages=[Message(role="user", content=clipped)])
