"""共用資料模型:原始檔、嚴重度、問題(Finding)。"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, fields
from enum import Enum


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

    @property
    def weight(self) -> float:
        return _WEIGHTS[self]

    @property
    def label(self) -> str:
        return _LABELS[self]


_WEIGHTS = {Severity.CRITICAL: 10, Severity.HIGH: 5, Severity.MEDIUM: 2, Severity.LOW: 0.5}
_LABELS = {Severity.CRITICAL: "嚴重", Severity.HIGH: "高", Severity.MEDIUM: "中", Severity.LOW: "低"}
SEVERITY_LABELS = {s.value: s.label for s in Severity}


@dataclass(frozen=True)
class SourceFile:
    path: str        # 相對於專案根目錄,使用 / 分隔
    language: str
    sha256: str
    loc: int         # 非空白行數


@dataclass
class Finding:
    rule_id: str
    source: str      # ruff / bandit / radon / architecture / ai / parser
    category: str
    severity: Severity
    title: str
    message: str
    file_path: str
    line_start: int
    line_end: int
    snippet: str = ""
    symbol: str = ""
    risk: str = ""
    suggestion: str = ""
    cwe: str = ""
    confidence: float = 1.0
    verified: bool = True
    status: str = "new"      # new / persisting / reappeared
    mark: str = ""           # "" / false_positive / accepted_risk / no_change(不值得修改)
    # 同一行另一個工具也回報了同一件事(findings/merge.py):「來源:規則:指紋」,多個用分號隔開。指紋不含它
    also_reported: str = ""

    @property
    def fingerprint(self) -> str:
        normalized = re.sub(r"\s+", " ", self.snippet).strip()
        raw = f"{self.rule_id}|{self.file_path}|{self.symbol}|{normalized}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def to_dict(self) -> dict:
        data = asdict(self)
        data["severity"] = self.severity.value
        data["fingerprint"] = self.fingerprint
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Finding":
        names = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in names}
        kwargs["severity"] = Severity(kwargs["severity"])
        return cls(**kwargs)
