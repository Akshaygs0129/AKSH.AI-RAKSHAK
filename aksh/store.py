"""Thread-safe in-memory demo store. Data resets when the server restarts."""

from copy import deepcopy
from threading import RLock
from uuid import uuid4
from datetime import datetime, timezone

_lock = RLock()

_initial_customers = {
    "C101": {"customer_id": "C101", "address": "12 Lake Road"},
    "C102": {"customer_id": "C102", "address": "8 Garden Street"},
}
_customers = deepcopy(_initial_customers)
_audit_events: list[dict] = []
_approvals: dict[str, dict] = {}
_initial_employees = {"E101": {"employee_id": "E101", "name": "Sample Field Employee", "active": True}}
_initial_visits = {
    "V-BLR-001": {
        "visit_id": "V-BLR-001",
        "employee_id": "E101",
        "city": "Bengaluru",
        "status": "COMPLETED"
    },
    "V-BLR-TEST-002": {
        "visit_id": "V-BLR-TEST-002",
        "employee_id": "E101",
        "city": "Bengaluru",
        "status": "COMPLETED"
    },
    "V-BLR-TEST-003": {
    "visit_id": "V-BLR-TEST-003",
    "employee_id": "E101",
    "city": "Bengaluru",
    "status": "COMPLETED"
}
}
_employees = deepcopy(_initial_employees)
_visits = deepcopy(_initial_visits)
_expense_claims: list[dict] = []
_idempotency: dict[str, dict] = {}

def reset_demo_data() -> None:
    global _customers, _audit_events, _approvals, _employees, _visits, _expense_claims, _idempotency
    with _lock:
        _customers = deepcopy(_initial_customers)
        _audit_events = []
        _approvals = {}
        _employees = deepcopy(_initial_employees)
        _visits = deepcopy(_initial_visits)
        _expense_claims = []
        _idempotency = {}

def get_customer(customer_id: str) -> dict | None:
    with _lock:
        customer = _customers.get(customer_id)
        return deepcopy(customer) if customer else None

def update_address(customer_id: str, address: str) -> None:
    with _lock:
        if customer_id not in _customers:
            raise KeyError(customer_id)
        _customers[customer_id]["address"] = address

def append_audit_event(event: dict) -> None:
    with _lock:
        _audit_events.append(deepcopy(event))

def list_audit_events() -> list[dict]:
    with _lock:
        return deepcopy(_audit_events)

def create_approval(request_data: dict) -> dict:
    approval_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    approval = {
        "approval_id": approval_id,
        **deepcopy(request_data),
        "status": "PENDING",
        "created_at": now,
        "reviewed_at": None,
        "reviewer": None,
        "review_comment": "",
    }
    with _lock:
        _approvals[approval_id] = approval
        return deepcopy(approval)

def get_approval(approval_id: str) -> dict | None:
    with _lock:
        item = _approvals.get(approval_id)
        return deepcopy(item) if item else None

def list_approvals(status: str | None = None) -> list[dict]:
    with _lock:
        items = [deepcopy(v) for v in _approvals.values()]
    if status:
        items = [x for x in items if x["status"] == status]
    return sorted(items, key=lambda x: x["created_at"], reverse=True)

def get_employee(employee_id: str) -> dict | None:
    with _lock:
        item = _employees.get(employee_id)
        return deepcopy(item) if item else None

def get_visit(visit_id: str) -> dict | None:
    with _lock:
        item = _visits.get(visit_id)
        return deepcopy(item) if item else None


def list_expense_claims() -> list[dict]:
    with _lock:
        return deepcopy(_expense_claims)

def find_duplicate_claim(employee_id: str, visit_id: str, category: str) -> bool:
    with _lock:
        return any(c["employee_id"] == employee_id and c["visit_id"] == visit_id and c["category"] == category
                   and c.get("status") != "REJECTED" for c in _expense_claims)

def find_pending_expense_claim(employee_id: str, visit_id: str, category: str) -> bool:
    with _lock:
        return any(a.get("action") == "create_expense_claim" and a.get("status") == "PENDING"
                   and a.get("employee_id") == employee_id and a.get("visit_id") == visit_id
                   and a.get("category") == category for a in _approvals.values())

def get_idempotent_result(key: str) -> dict | None:
    with _lock:
        value = _idempotency.get(key)
        return deepcopy(value) if value else None

def save_idempotent_result(key: str, value: dict) -> None:
    with _lock:
        _idempotency[key] = deepcopy(value)

def create_expense_claim(claim: dict) -> dict:
    with _lock:
        item = {"claim_id": str(uuid4()), **deepcopy(claim), "status": "SUBMITTED",
                "created_at": datetime.now(timezone.utc).isoformat()}
        _expense_claims.append(item)
        return deepcopy(item)

def resolve_approval(
    approval_id: str,
    decision: str,
    reviewer: str,
    comment: str,
    authorize_receipt_exception: bool = False
) -> tuple[dict | None, str]:
    """
    Resolve a pending approval request.

    APPROVE:
        Revalidate all required conditions before executing a write.

    REJECT:
        Reject the request without executing a protected write.
        Approval-specific validations must not block rejection.
    """

    decision = decision.upper().strip()

    if decision not in ("APPROVE", "REJECT"):
        return None, "INVALID_DECISION"

    with _lock:
        item = _approvals.get(approval_id)

        if item is None:
            return None, "NOT_FOUND"

        if item["status"] != "PENDING":
            return deepcopy(item), "ALREADY_RESOLVED"

        executed = decision == "APPROVE"
        is_expense = item.get("action") == "create_expense_claim"

        customer_id = item.get("customer_id")
        customer = _customers.get(customer_id) if customer_id else None

        previous_address = customer["address"] if customer else None

        # ==================================================
        # APPROVAL-ONLY VALIDATION
        # These checks must NEVER prevent a rejection.
        # ==================================================

        if executed:

            if is_expense:

                visit = _visits.get(item.get("visit_id"))
                employee = _employees.get(item.get("employee_id"))

                duplicate = any(
                    c["employee_id"] == item["employee_id"]
                    and c["visit_id"] == item["visit_id"]
                    and c["category"] == item["category"]
                    and c.get("status") != "REJECTED"
                    for c in _expense_claims
                )

                # Revalidate employee, visit and duplicate status.
                if (
                    not employee
                    or not employee.get("active")
                    or not visit
                    or visit.get("status") != "COMPLETED"
                    or duplicate
                ):
                    return None, "REVALIDATION_FAILED"

                # Mandatory spoken read-back confirmation.
                if not item.get("spoken_readback_confirmed"):
                    return None, "READBACK_REQUIRED"

                # Missing receipt requires explicit exception authorization.
                if (
                    not item.get("receipt_attached")
                    and not (
                        authorize_receipt_exception
                        and comment
                        and comment.strip()
                    )
                ):
                    return None, "RECEIPT_EXCEPTION_REQUIRES_REASON"

                # Create expense claim only after all validations pass.
                claim = {
                    "employee_id": item["employee_id"],
                    "visit_id": item["visit_id"],
                    "city": item["city"],
                    "category": item["category"],
                    "amount_inr": item["amount_inr"],
                    "receipt_attached": item["receipt_attached"],
                    "submitted_by": item["agent_id"],
                    "approval_id": approval_id,
                    "receipt_exception_authorized": (
                        not item.get("receipt_attached")
                    ),
                }

                created = {
                    "claim_id": str(uuid4()),
                    **claim,
                    "status": "SUBMITTED",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }

                _expense_claims.append(created)

                item["claim_id"] = created["claim_id"]

            else:

                # Customer validation is needed only for approval.
                if customer is None:
                    return None, "CUSTOMER_MISSING"

                customer["address"] = item["new_address"]

        # ==================================================
        # FINALIZE APPROVAL OR REJECTION
        # ==================================================

        now = datetime.now(timezone.utc).isoformat()

        item["status"] = "APPROVED" if executed else "REJECTED"
        item["reviewed_at"] = now
        item["reviewer"] = reviewer
        item["review_comment"] = comment
        item["executed"] = executed

        # ==================================================
        # AUDIT EVENT
        # ==================================================

        reason_codes = (
            ["HUMAN_APPROVED"]
            if executed
            else ["HUMAN_REJECTED"]
        )

        if (
            executed
            and is_expense
            and not item.get("receipt_attached")
        ):
            reason_codes.append("RECEIPT_EXCEPTION_AUTHORIZED")

        event = {
            "event_id": str(uuid4()),
            "timestamp": now,

            "agent_id": item["agent_id"],
            "action": item.get(
                "action",
                "update_customer_address"
            ),

            "customer_id": customer_id,
            "employee_id": item.get("employee_id"),
            "visit_id": item.get("visit_id"),

            # Fixed: category now appears in audit records.
            "category": item.get("category"),

            "amount_inr": item.get("amount_inr"),

            "decision": item["status"],
            "reason_codes": reason_codes,

            "executed": executed,
            "claim_id": item.get("claim_id"),

            "previous_address": previous_address,
            "requested_address": item.get("new_address"),
            "resulting_address": (
                customer["address"] if customer else None
            ),

            "approval_id": approval_id,
            "reviewer": reviewer,
            "review_comment": comment,
        }

        _audit_events.append(event)

        item["audit_event_id"] = event["event_id"]
        item["previous_address"] = previous_address
        item["resulting_address"] = (
            customer["address"] if customer else None
        )

        return deepcopy(item), "OK"