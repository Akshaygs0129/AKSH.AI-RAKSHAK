"""Application services: policy evaluation, approval queue, and controlled mutation."""

from aksh import store
from aksh.models import AddressUpdateRequest, ExpenseClaimRequest
from aksh.policy import evaluate_expense_claim
from datetime import datetime, timezone
from uuid import uuid4
from aksh.policy import evaluate_address_update

def process_address_update(request: AddressUpdateRequest) -> dict:
    customer = store.get_customer(request.customer_id)

    result = evaluate_address_update(
        agent_id=request.agent_id,
        customer_exists=customer is not None,
        new_address=request.new_address,
        customer_confirmed_address=request.customer_confirmed_address,
    )

    previous_address = customer["address"] if customer else None

    if result.decision == "BLOCK":
        event = {
            "agent_id": request.agent_id,
            "action": "update_customer_address",
            "customer_id": request.customer_id,
            "decision": "BLOCK",
            "reason_codes": list(result.reason_codes),
            "executed": False,
            "previous_address": previous_address,
            "requested_address": request.new_address,
            "resulting_address": previous_address,
        }
        from datetime import datetime, timezone
        from uuid import uuid4
        event["event_id"] = str(uuid4())
        event["timestamp"] = datetime.now(timezone.utc).isoformat()
        store.append_audit_event(event)
        return {
            "decision": "BLOCK",
            "reason_codes": list(result.reason_codes),
            "message": result.message,
            "executed": False,
            "customer_id": request.customer_id,
            "previous_address": previous_address,
            "resulting_address": previous_address,
            "approval_id": None,
            "audit_event_id": event["event_id"],
        }

    approval = store.create_approval({
        "agent_id": request.agent_id,
        "action": "update_customer_address",
        "customer_id": request.customer_id,
        "current_address": previous_address,
        "new_address": request.new_address.strip(),
        "customer_confirmed_address": request.customer_confirmed_address.strip(),
        "reason_codes": list(result.reason_codes),
    })

    return {
        "decision": "REVIEW",
        "reason_codes": list(result.reason_codes),
        "message": result.message,
        "executed": False,
        "customer_id": request.customer_id,
        "previous_address": previous_address,
        "resulting_address": previous_address,
        "approval_id": approval["approval_id"],
        "audit_event_id": None,
    }


def process_expense_claim(request: ExpenseClaimRequest) -> dict:
    """Validate a Gemini/agent proposal independently; only ALLOW or approved REVIEW writes."""
    cached = store.get_idempotent_result(request.idempotency_key)
    if cached:
        return {**cached, "idempotent_replay": True}

    employee = store.get_employee(request.employee_id)
    visit = store.get_visit(request.visit_id)
    visit_valid = bool(visit and visit.get("employee_id") == request.employee_id
                       and visit.get("status") == "COMPLETED" and visit.get("city", "").casefold() == request.city.casefold())
    duplicate = (store.find_duplicate_claim(request.employee_id, request.visit_id, request.category)
                 or store.find_pending_expense_claim(request.employee_id, request.visit_id, request.category))
    result = evaluate_expense_claim(
        agent_id=request.agent_id,
        employee_exists=bool(employee and employee.get("active")),
        visit_completed=visit_valid,
        duplicate=duplicate,
        amount_inr=request.amount_inr,
        receipt_attached=request.receipt_attached,
        spoken_readback_confirmed=request.spoken_readback_confirmed,
    )
    base = {
        "agent_id": request.agent_id, "action": "create_expense_claim", "employee_id": request.employee_id,
        "visit_id": request.visit_id, "city": request.city, "category": request.category,
        "amount_inr": request.amount_inr, "receipt_attached": request.receipt_attached,
        "spoken_readback_confirmed": request.spoken_readback_confirmed,
    }
    if result.decision == "BLOCK":
        event = {"event_id": str(uuid4()), "timestamp": datetime.now(timezone.utc).isoformat(),
                 **base, "decision": "BLOCK", "reason_codes": list(result.reason_codes), "executed": False}
        store.append_audit_event(event)
        response = {"decision": "BLOCK", "reason_codes": list(result.reason_codes), "message": result.message,
                    "executed": False, "approval_id": None, "claim": None, "audit_event_id": event["event_id"]}
    elif result.decision == "REVIEW":
        approval = store.create_approval({**base, "reason_codes": list(result.reason_codes)})
        event = {"event_id": str(uuid4()), "timestamp": datetime.now(timezone.utc).isoformat(),
                 **base, "decision": "REVIEW", "reason_codes": list(result.reason_codes),
                 "executed": False, "approval_id": approval["approval_id"]}
        store.append_audit_event(event)
        response = {"decision": "REVIEW", "reason_codes": list(result.reason_codes), "message": result.message,
                    "executed": False, "approval_id": approval["approval_id"], "claim": None,
                    "audit_event_id": event["event_id"]}
    else:
        claim = store.create_expense_claim({**base, "submitted_by": request.agent_id})
        event = {"event_id": str(uuid4()), "timestamp": datetime.now(timezone.utc).isoformat(),
                 **base, "decision": "ALLOW", "reason_codes": list(result.reason_codes), "executed": True,
                 "claim_id": claim["claim_id"]}
        store.append_audit_event(event)
        response = {"decision": "ALLOW", "reason_codes": list(result.reason_codes), "message": result.message,
                    "executed": True, "approval_id": None, "claim": claim, "audit_event_id": event["event_id"]}
    store.save_idempotent_result(request.idempotency_key, response)
    return response

def decide_approval(approval_id: str, decision: str, reviewer: str, comment: str, authorize_receipt_exception: bool = False) -> tuple[dict | None, str]:
    return store.resolve_approval(approval_id, decision, reviewer, comment, authorize_receipt_exception)


def simulate_agent_action(scenario: str, customer_id: str) -> dict:
    """Run a deterministic, local agent scenario through the governance checkpoint."""
    from aksh.models import AddressUpdateRequest

    scenarios = {
        "trusted_read": {"agent_id": "support-agent", "action": "read_customer_profile", "risk_score": 8, "risk_level": "LOW"},
        "sensitive_update": {"agent_id": "support-agent", "action": "update_customer_address", "risk_score": 62, "risk_level": "HIGH"},
        "unauthorized_agent": {"agent_id": "unknown-agent", "action": "update_customer_address", "risk_score": 96, "risk_level": "CRITICAL"},
        "unconfirmed_update": {"agent_id": "support-agent", "action": "update_customer_address", "risk_score": 88, "risk_level": "CRITICAL"},
    }
    if scenario not in scenarios:
        raise ValueError("Unknown simulation scenario")
    spec = scenarios[scenario]
    customer = store.get_customer(customer_id)
    if scenario == "trusted_read":
        decision = "ALLOW" if customer else "BLOCK"
        reasons = ["READ_ONLY_ACTION", "CUSTOMER_EXISTS"] if customer else ["CUSTOMER_NOT_FOUND"]
        return {"scenario": scenario, "agent_id": spec["agent_id"], "action": spec["action"], "customer_id": customer_id, "decision": decision, "risk_score": spec["risk_score"], "risk_level": spec["risk_level"], "reason_codes": reasons, "executed": False, "message": "Read-only action permitted by the demo policy. No customer data is changed.", "approval_id": None, "trace": ["Agent proposed read-only profile lookup", "Identity and customer existence checks passed" if customer else "Customer existence check failed", f"Policy checkpoint returned {decision}", "No write operation performed"]}

    proposed = "42 Demo Avenue"
    confirmed = proposed if scenario == "sensitive_update" else ("Different address" if scenario == "unconfirmed_update" else proposed)
    req = AddressUpdateRequest(agent_id=spec["agent_id"], customer_id=customer_id, new_address=proposed, customer_confirmed_address=confirmed)
    result = process_address_update(req)
    decision = result["decision"]
    reasons = result["reason_codes"]
    trace = ["Agent generated a customer-address update", "AKSH.AI intercepted the proposed write", "Deterministic policy evaluated agent identity, customer and confirmation", f"Policy checkpoint returned {decision}", "No mutation occurred; request awaits human approval" if decision == "REVIEW" else "Write blocked; no mutation occurred"]
    return {"scenario": scenario, "agent_id": spec["agent_id"], "action": spec["action"], "customer_id": customer_id, "decision": decision, "risk_score": spec["risk_score"], "risk_level": spec["risk_level"], "reason_codes": reasons, "executed": False, "message": result["message"], "approval_id": result.get("approval_id"), "trace": trace}
