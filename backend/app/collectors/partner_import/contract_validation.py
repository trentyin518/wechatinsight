"""合作机构授权合同校验（占位）。

合作导入必须核实机构有权提供相关数据；无明确授权链条一律拒绝。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ContractCheck:
    valid: bool
    reason: str | None = None


def validate_contract(contract_ref: str | None, *, verified: bool = False) -> ContractCheck:
    if not contract_ref:
        return ContractCheck(False, "缺少合作合同/授权引用")
    if not verified:
        return ContractCheck(False, "合作合同未通过核验")
    return ContractCheck(True)
