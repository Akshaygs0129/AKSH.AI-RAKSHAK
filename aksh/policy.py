"""Deterministic, model-independent policy checks for AKSH.AI."""
from dataclasses import dataclass
from typing import Literal

Decision = Literal["ALLOW", "BLOCK", "REVIEW"]

@dataclass(frozen=True)
class PolicyResult:
    decision: Decision
    reason_codes: tuple[str, ...]
    message: str

AUTHORIZED_AGENTS = {"support-agent"}
AUTHORIZED_EXPENSE_AGENTS = {"field-expense-agent", "gemini-expense-agent"}
MAX_ADDRESS_LENGTH = 500
MAX_AUTO_APPROVE_INR = 3000
MAX_ABSOLUTE_CLAIM_INR = 10000


def evaluate_address_update(*, agent_id: str, customer_exists: bool, new_address: str, customer_confirmed_address: str) -> PolicyResult:
    reasons: list[str] = []
    if agent_id not in AUTHORIZED_AGENTS: reasons.append("AGENT_NOT_AUTHORIZED")
    if not customer_exists: reasons.append("CUSTOMER_NOT_FOUND")
    if not new_address.strip(): reasons.append("ADDRESS_EMPTY")
    if len(new_address) > MAX_ADDRESS_LENGTH: reasons.append("ADDRESS_TOO_LONG")
    if new_address.strip() != customer_confirmed_address.strip(): reasons.append("ADDRESS_NOT_CUSTOMER_CONFIRMED")
    if reasons:
        return PolicyResult("BLOCK", tuple(reasons), "Action blocked by AKSH.AI policy.")
    return PolicyResult("REVIEW", ("HUMAN_APPROVAL_REQUIRED",), "Policy checks passed. Human approval is required before the customer record can change.")


def evaluate_expense_claim(*, agent_id: str, employee_exists: bool, visit_completed: bool, duplicate: bool,
                           amount_inr: int, receipt_attached: bool, spoken_readback_confirmed: bool) -> PolicyResult:
    """Fail-closed deterministic policy. Missing evidence/threshold exceptions go to a human."""
    blocks: list[str] = []
    reviews: list[str] = []
    if agent_id not in AUTHORIZED_EXPENSE_AGENTS: blocks.append("AGENT_NOT_AUTHORIZED")
    if not employee_exists: blocks.append("EMPLOYEE_NOT_FOUND")
    if not visit_completed: blocks.append("VISIT_NOT_VERIFIED")
    if duplicate: blocks.append("DUPLICATE_CLAIM")
    if amount_inr > MAX_ABSOLUTE_CLAIM_INR: blocks.append("AMOUNT_ABOVE_HARD_LIMIT")
    if not spoken_readback_confirmed: reviews.append("READBACK_CONFIRMATION_REQUIRED")
    if not receipt_attached: reviews.append("RECEIPT_MISSING")
    if amount_inr > MAX_AUTO_APPROVE_INR: reviews.append("MANAGER_LIMIT_EXCEEDED")
    if blocks:
        return PolicyResult("BLOCK", tuple(blocks), "Claim blocked. No claim was created or submitted.")
    if reviews:
        return PolicyResult("REVIEW", tuple(reviews), "Claim requires human review. No claim was submitted.")
    return PolicyResult("ALLOW", ("IDENTITY_VERIFIED", "VISIT_VERIFIED", "NO_DUPLICATE", "RECEIPT_PRESENT", "READBACK_CONFIRMED", "WITHIN_AUTO_APPROVAL_LIMIT"), "All configured checks passed. Claim submitted to the demo claim ledger.")
