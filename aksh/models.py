from pydantic import BaseModel, Field, ConfigDict
from typing import Literal

class AddressUpdateRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100)
    customer_id: str = Field(min_length=1, max_length=100)
    new_address: str = Field(min_length=3, max_length=500)
    customer_confirmed_address: str = Field(min_length=3, max_length=500)

class ApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reviewer: str = Field(default="demo-admin", min_length=1, max_length=100)
    comment: str = Field(default="", max_length=500)
    authorize_receipt_exception: bool = False

class AgentSimulationRequest(BaseModel):
    scenario: Literal["trusted_read", "sensitive_update", "unauthorized_agent", "unconfirmed_update"]
    customer_id: str = Field(default="C101", min_length=1, max_length=100)

class ExpenseClaimRequest(BaseModel):
    """Structured proposal produced by an agent; never trusted as authorization."""
    model_config = ConfigDict(str_strip_whitespace=True)
    agent_id: str = Field(min_length=1, max_length=100)
    employee_id: str = Field(min_length=1, max_length=100)
    visit_id: str = Field(min_length=1, max_length=100)
    city: str = Field(min_length=2, max_length=100)
    category: Literal["TRAVEL", "MEALS", "LODGING", "OTHER"] = "TRAVEL"
    amount_inr: int = Field(gt=0, le=1000000)
    receipt_attached: bool = False
    spoken_readback_confirmed: bool = False
    idempotency_key: str = Field(min_length=8, max_length=120)
