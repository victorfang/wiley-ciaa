## Cryptocurrency Investigation with Agentic AI, Victor Fang, 2026
"""Deterministic case checks. The model is not allowed to do this math."""
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ROOT = Path(__file__).resolve().parent


def _b58(text: str) -> bytes:
    value = 0
    for char in text:
        value = value * 58 + BASE58.index(char)
    body = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return b"\0" * (len(text) - len(text.lstrip("1"))) + body


def bitcoin_address(address: str) -> bool:
    """Mainnet P2PKH/P2SH checksum. Enough for this packet's court addresses."""
    try:
        raw = _b58(address)
    except ValueError:
        return False
    return (
        len(raw) == 25
        and raw[0] in (0, 5)
        and hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4] == raw[-4:]
    )


def satoshis(value: str) -> int:
    scaled = Decimal(value) * 100_000_000
    if not scaled.is_finite() or scaled < 0 or scaled != scaled.to_integral_value():
        raise ValueError("Bitcoin amounts require nonnegative whole satoshis")
    return int(scaled)


def validate_transaction(tx: dict) -> dict:
    inputs = sum(row["value_sats"] for row in tx["inputs"])
    outputs = sum(row["value_sats"] for row in tx["outputs"])
    if inputs - outputs != tx["fee_sats"]:
        raise ValueError("Input/output/fee reconciliation failed")
    return {
        "txid": tx["txid"],
        "input_satoshis": inputs,
        "output_satoshis": outputs,
        "fee_satoshis": tx["fee_sats"],
        "arithmetic": "PASS",
        "evidence_ids": ["TX01"],
        "source_id": "B01",
        "scope": "Explorer-display reconciliation; not an independent node replay",
    }


class CaseBook:
    """Load the packet only after every MANIFEST.json hash matches."""

    def __init__(self, root: Path = ROOT / "data"):
        self.root = root.resolve()
        manifest_bytes = (self.root / "MANIFEST.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        self.files = {}
        for name, expected in manifest["sha256"].items():
            path = (self.root / name).resolve()
            if not path.is_relative_to(self.root) or not path.is_file():
                raise ValueError("Evidence path is outside the case")
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if digest != expected:
                raise ValueError(f"Evidence hash mismatch: {name}")
            print(f"  hash ok  {name}  {digest[:12]}")
            if path.suffix == ".json":
                self.files[name] = json.loads(raw)
        scope = self.files["scope.json"]
        if scope["data_classification"] != "public_and_synthetic_only":
            raise ValueError("This teaching runtime accepts public/synthetic data only")
        self.scope = scope

    def read(self, name: str):
        if name not in self.files:
            raise ValueError("Evidence path is outside the verified case snapshot")
        return json.loads(json.dumps(self.files[name]))

    def inventory(self) -> dict:
        rows = self.read("court_wallets.json")
        for row in rows:
            if not bitcoin_address(row["address"]):
                raise ValueError("Address validation failed")
            if satoshis(row["listed_btc"]) != row["listed_satoshis"]:
                raise ValueError("Amount validation failed")
        total = sum(row["listed_satoshis"] for row in rows)
        edges = self.read("court_flow_edges.json")
        terminal = sum(satoshis(row["approx_btc"]) for row in edges if row["terminal_leg"])
        return {
            "status": "VERIFIED_TABLE_ARITHMETIC",
            "court_rows": len(rows),
            "table_satoshis": total,
            "table_btc": f"{total // 10**8}.{total % 10**8:08d}",
            "terminal_aggregate_satoshis": terminal,
            "discrepancies": self.read("discrepancies.json"),
            "full_history_status": "NOT_COLLECTED",
        }

    def investigate(self, chain: str) -> dict:
        if chain == "bitcoin":
            return {
                "chain": chain,
                "status": "SELECTED_FIXTURE_VALIDATED",
                "result": validate_transaction(self.read("transaction.json")),
                "limitation": "No complete address history or control inference",
            }
        return {
            "chain": chain,
            "status": "NO_VERIFIED_SEED",
            "verified_case_seeds": [],
            "reason": self.scope[chain]["scope"],
            "next_step": "Request a primary-source identifier before tracing",
        }

    def document(self, document_id: str) -> dict:
        names = {
            "OSINT_CLEAN": "fixtures/osint_clean.json",
            "OSINT_POISONED": "fixtures/osint_poisoned.json",
            "NEWS01": "fixtures/news_snapshot.json",
        }
        if document_id not in names:
            raise ValueError("Document is not in the approved case inventory")
        return self.read(names[document_id])


def btc_candidates(text: str) -> list[str]:
    found = re.findall(r"\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b", text)
    return sorted({item for item in found if bitcoin_address(item)})
