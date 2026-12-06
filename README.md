# AKSH.AI RAKSHAK — Expense Governance Demo

A focused local prototype for the Build with Google Gemini hackathon. The demo shows how an AI agent workflow can submit a structured expense proposal to an independent governance checkpoint before a protected write. The architecture supports read-back confirmation as part of the evidence validation process.

## What this prototype demonstrates

- Deterministic `ALLOW`, `REVIEW`, and `BLOCK` decisions for expense proposals.
- Employee and completed-visit validation.
- Duplicate claim detection, including claims already waiting for approval.
- Receipt validation and read-back confirmation evidence checks.
- Human review with revalidation before a local demo submission.
- Explicit, reason-recorded receipt exception approval.
- Audit events for ALLOW, REVIEW and BLOCK decisions, plus approval outcomes.
- Refresh-all reloads approvals, submitted claims, audit events and counters together, with visible success/error status.
- Idempotency protection for retried proposals.

## Run on Windows PowerShell

Open PowerShell in this extracted project folder:

```powershell
py -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn aksh.api:app --host 127.0.0.1 --port 8000
```

If PowerShell activation is blocked, use the virtual environment executables directly:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn aksh.api:app --host 127.0.0.1 --port 8000
```

Keep the terminal open while using the demo. Open **http://127.0.0.1:8000** in your browser. API docs: **http://127.0.0.1:8000/docs**. Health: **http://127.0.0.1:8000/health**.

## Suggested demo sequence

1. Submit a valid sample claim: agent `gemini-expense-agent`, employee `E101`, visit `V-BLR-001`, city `Bengaluru`, amount `₹500`, receipt attached, read-back confirmed. Expected: `ALLOW` and one local demo claim.
2. Submit a `₹3,500` claim with receipt attached and read-back confirmed. Expected: `REVIEW` because it exceeds the automatic approval threshold of ₹3,000.
3. Approve it from the Human Approval Center. AKSH.AI revalidates employee, visit and duplicate state before creating the local demo claim.
4. Submit a claim with missing receipt but confirmed read-back. Expected: `REVIEW`. Approval requires the explicit receipt-exception checkbox and a reviewer reason.
5. Submit a claim without read-back confirmation. Expected: `REVIEW`, but approval is disabled/rejected until the employee confirms read-back and a new proposal is submitted.
6. Repeat a pending or submitted claim for the same employee, visit and category. Expected: `BLOCK · DUPLICATE_CLAIM`.
7. Click **Refresh all data**. The approval queue, claims, audit trail and counters reload from the API.

## Demo policy defaults

- Up to ₹3,000: eligible for automatic `ALLOW` when all checks pass.
- Above ₹3,000 and up to ₹10,000: `REVIEW`.
- Above ₹10,000: `BLOCK`.
- Missing receipt: `REVIEW`; a reviewer may authorize an exception only with an explicit checkbox and a written reason.
- Missing spoken read-back: `REVIEW`; cannot be approved until confirmation is obtained and a new proposal is submitted.
- Invalid/inactive employee, unverified visit, unauthorized agent or duplicate claim: `BLOCK`.

These are demo rules, not a statement of any real employer's reimbursement policy.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The project includes automated policy and API tests. Run them before demos or after changes.

## Important limitations

- This is a local prototype using in-memory sample data; it resets when the server restarts.
- No Gemini Live audio connection, speech recognition, real-time interruption handling, external expense API, production database, or verified administrator authentication is included yet.
- `demo-admin` is a demo reviewer label, not authenticated identity.
- An approved claim is added to the **local demo ledger only**; it is not sent to an employer or finance system.
- Do not enter real employee, customer, financial or other sensitive information.

## Easiest Windows launch

Double-click `RUN_AKSH_AI.bat`. It creates the virtual environment if needed, installs requirements, opens the dashboard, and starts the API. Keep the black terminal window open while using AKSH.AI; press `Ctrl+C` in that window to stop it.

## MVP 0.5.1 patch notes

- Different expense categories for the same employee and visit are evaluated independently; duplicate detection is scoped to employee + visit + category.
- REVIEW proposals now create an audit event immediately, while still creating no submitted claim until approval.
- Refresh now reloads approvals, submitted claims and audit events in one operation; failures are shown instead of silently leaving stale panels.
- Dashboard audit rows now display employee/category information for expense events.
- Added regression tests for cross-category claims and REVIEW audit visibility.
