from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from aksh import store
from aksh.models import AddressUpdateRequest, ApprovalDecisionRequest, AgentSimulationRequest, ExpenseClaimRequest
from aksh.service import process_address_update, process_expense_claim, decide_approval, simulate_agent_action

app = FastAPI(
    title="AKSH.AI Customer Action Guard",
    version="0.5.1",
    description="Local-first demo for policy enforcement and human approval before customer-record updates.",
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "product": "AKSH.AI", "version": "0.5.1"}

@app.get("/customers/{customer_id}")
def read_customer(customer_id: str) -> dict:
    customer = store.get_customer(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer

@app.post("/agent/actions/update-address")
def update_customer_address(request: AddressUpdateRequest) -> dict:
    return process_address_update(request)

@app.get("/approvals")
def read_approvals(status: str | None = Query(default=None, pattern="^(PENDING|APPROVED|REJECTED)$")) -> list[dict]:
    return store.list_approvals(status)

@app.post("/approvals/{approval_id}/decision")
def review_approval(approval_id: str, request: ApprovalDecisionRequest) -> dict:
    result, status = decide_approval(
        approval_id=approval_id,
        decision=request.decision,
        reviewer=request.reviewer,
        comment=request.comment,
        authorize_receipt_exception=request.authorize_receipt_exception,
    )
    if status == "NOT_FOUND":
        raise HTTPException(status_code=404, detail="Approval request not found")
    if status == "ALREADY_RESOLVED":
        raise HTTPException(status_code=409, detail=f"Request already {result['status'].lower()}")
    if status == "CUSTOMER_MISSING":
        raise HTTPException(status_code=409, detail="Customer record no longer exists")
    if status == "REVALIDATION_FAILED":
        raise HTTPException(status_code=409, detail="Approval failed revalidation: employee, visit or duplicate-claim state changed")
    if status == "READBACK_REQUIRED":
        raise HTTPException(status_code=409, detail="Cannot approve: employee read-back confirmation is missing. Obtain confirmation and submit a new proposal.")
    if status == "RECEIPT_EXCEPTION_REQUIRES_REASON":
        raise HTTPException(status_code=409, detail="Missing receipt requires an explicitly authorized exception and a reviewer reason.")
    return result

@app.get("/audit")
def read_audit_events() -> list[dict]:
    return store.list_audit_events()


@app.post("/simulator/run")
def run_agent_simulation(request: AgentSimulationRequest) -> dict:
    try:
        return simulate_agent_action(request.scenario, request.customer_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/agent/actions/expense-claim")
def submit_expense_claim(request: ExpenseClaimRequest) -> dict:
    return process_expense_claim(request)

@app.get("/employees/{employee_id}")
def read_employee(employee_id: str) -> dict:
    employee = store.get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee

@app.get("/visits/{visit_id}")
def read_visit(visit_id: str) -> dict:
    visit = store.get_visit(visit_id)
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found")
    return visit


@app.get("/expense-claims")
def read_expense_claims() -> list[dict]:
    return store.list_expense_claims()
