
const $ = id => document.getElementById(id);
let currentCustomer = null;

async function api(url, options={}) {
 const response = await fetch(url, options);
 const data = await response.json().catch(()=>({detail:"Invalid server response"}));
 if(!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
 return data;
}

async function submitExpense() {
 const btn = $("expenseBtn"); btn.disabled = true; btn.textContent = "Evaluating proposal...";
 const payload = {agent_id:$("expenseAgent").value.trim(), employee_id:$("employeeId").value.trim(),
  visit_id:$("visitId").value.trim(), city:$("expenseCity").value.trim(), category:$("expenseCategory").value,
  amount_inr:Number($("expenseAmount").value), receipt_attached:$("receiptAttached").checked,
  spoken_readback_confirmed:$("readbackConfirmed").checked, idempotency_key:crypto.randomUUID()};
 try {
  const data = await api("/agent/actions/expense-claim", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  const cls=data.decision.toLowerCase();
  $("result").innerHTML=`<h2>Latest governance decision</h2><div class="decision ${cls}">${data.decision}</div><b>${escapeHtml((data.reason_codes||[]).join(" · "))}</b><p class="muted">${escapeHtml(data.message)}</p><p class="muted">Protected write executed: <b>${data.executed?"Yes — local demo ledger":"No"}</b></p>`;
  $("expenseResult").innerHTML=`<div class="decision ${cls}">${data.decision}</div><b>${escapeHtml((data.reason_codes||[]).join(" · "))}</b><p class="muted">${escapeHtml(data.message)}</p><p class="muted">Executed: <b>${data.executed?"Yes":"No"}</b>${data.approval_id?` · Approval: ${escapeHtml(data.approval_id)}`:""}</p>`;
  await refreshAll();
 } catch(error) { $("expenseResult").innerHTML=`<div class="empty">${escapeHtml(error.message)}</div>`; }
 finally {btn.disabled=false;btn.textContent="Evaluate expense proposal";}
}
function renderApprovals(items) {
 $("queueLabel").textContent = `(${items.filter(x=>x.status==="PENDING").length} pending)`;
 if(!items.length) {
  $("approvalList").innerHTML = '<div class="empty">No approval requests yet. Submit an expense proposal to create one.</div>';
  return;
 }
 $("approvalList").innerHTML = items.map(item => `
  <article class="approval">
   <div class="approval-head">
    <div><b>${escapeHtml(item.action)}</b><div class="muted">${item.action==="create_expense_claim" ? `Employee ${escapeHtml(item.employee_id)} · Agent ${escapeHtml(item.agent_id)}` : `Customer ${escapeHtml(item.customer_id || "—")} · Agent ${escapeHtml(item.agent_id)}`}</div></div>
    <span class="pill ${item.status.toLowerCase()}">${item.status}</span>
   </div>
   <div class="diff">
    ${item.action==="create_expense_claim" ? `<div><small>EMPLOYEE / VISIT</small>${escapeHtml(item.employee_id)} · ${escapeHtml(item.visit_id)}<br>${escapeHtml(item.city)}</div><div><small>PROPOSED CLAIM</small>₹${Number(item.amount_inr).toLocaleString("en-IN")} · ${escapeHtml(item.category)}<br>Receipt: ${item.receipt_attached?"Attached":"Missing"}</div>` : `<div><small>CURRENT ADDRESS</small>${escapeHtml(item.current_address || "—")}</div><div><small>PROPOSED ADDRESS</small>${escapeHtml(item.new_address || "—")}</div>`}
   </div>
   <div class="muted">Reason: ${(item.reason_codes||[]).join(", ")} · Submitted: ${new Date(item.created_at).toLocaleString()}</div>
   ${item.status==="PENDING" ? `
    ${item.action==="create_expense_claim" && !item.spoken_readback_confirmed ? '<div class="muted" style="color:#fca5a5">Read-back confirmation is missing. This request cannot be approved; obtain confirmation and submit a new proposal.</div>' : ''}
    <label style="margin-top:12px">REVIEWER REASON${item.action==="create_expense_claim" && !item.receipt_attached ? ' (REQUIRED FOR RECEIPT EXCEPTION)' : ' (OPTIONAL)'}</label>
    <textarea id="comment-${item.approval_id}" placeholder="Record the review decision..."></textarea>
    ${item.action==="create_expense_claim" && !item.receipt_attached ? `<label><input type="checkbox" id="receipt-exception-${item.approval_id}" style="width:auto"> I explicitly authorize the missing-receipt exception</label>` : ''}
    <div class="actions">
     <button class="approve" ${item.action==="create_expense_claim" && !item.spoken_readback_confirmed ? 'disabled title="Read-back confirmation is required"' : ''} onclick="decide('${item.approval_id}','APPROVE')">Approve &amp; execute</button>
     <button class="reject" onclick="decide('${item.approval_id}','REJECT')">Reject request</button>
    </div>` : `
    <div class="muted" style="margin-top:10px">Reviewed by ${escapeHtml(item.reviewer || "—")} · ${item.review_comment ? escapeHtml(item.review_comment) : "No comment"}</div>
    <div class="muted">${item.claim_id ? `Demo claim submitted: ${escapeHtml(item.claim_id)}` : `Resulting address: ${escapeHtml(item.resulting_address || item.current_address || "—")}`}</div>`}
  </article>
 `).join("");
}

function escapeHtml(value) {
 return String(value).replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
}

async function decide(id, decision) {
 const comment = $(`comment-${id}`)?.value || "";
 const item = (await api("/approvals")).find(x=>x.approval_id===id);
 const exceptionBox = $(`receipt-exception-${id}`);
 const authorize_receipt_exception = Boolean(exceptionBox?.checked);
 if(decision==="APPROVE" && item?.action==="create_expense_claim" && !item.receipt_attached && (!authorize_receipt_exception || !comment.trim())) {
  alert("To approve without a receipt, check the exception box and provide a reviewer reason."); return;
 }
 const promptText = decision==="APPROVE"
  ? "Approve this request? AKSH.AI will revalidate it before the local demo submission."
  : "Reject this request? No demo submission will be created.";
 if(!confirm(promptText)) return;
 try {
  const result = await api(`/approvals/${id}/decision`, {
   method:"POST", headers:{"Content-Type":"application/json"},
   body:JSON.stringify({decision, reviewer:"demo-admin", comment, authorize_receipt_exception})
  });
  alert(result.status === "APPROVED" ? `Approved and revalidated. Demo claim ${result.claim_id || "submitted"}.` : "Rejected. No demo submission was created.");
  await refreshAll();
 } catch(error) {
  alert(error.message);
 }
}

async function loadApprovals() {
 const items = await api("/approvals");
 renderApprovals(items);
 return items;
}

async function loadAudit() {
 const events = await api("/audit");
 $("auditRows").innerHTML = events.length ? events.slice().reverse().map(e => `
  <div class="event">
   <span class="muted">${new Date(e.timestamp).toLocaleString()}</span>
   <span><b>${escapeHtml(e.action)}</b><br><span class="muted">${escapeHtml(e.agent_id)} · ${escapeHtml(e.customer_id)} · ${(e.reason_codes||[]).join(", ")}</span></span>
   <span class="status ${String(e.decision).toLowerCase()}">${escapeHtml(e.decision)}${e.executed?" · DONE":""}</span>
  </div>`).join("") : '<div class="empty">No audit events recorded yet.</div>';
 return events;
}

async function refreshAll() {
 const button = $("refreshBtn");
 if(button) { button.disabled=true; button.textContent="Refreshing..."; }
 $("refreshStatus").textContent = "Refreshing approvals, claims, audit trail and counters...";
 try {
  const [approvals, events, claims] = await Promise.all([
   api("/approvals"), api("/audit"), api("/expense-claims")
  ]);
  renderApprovals(approvals);
  renderAudit(events);
  renderExpenseClaims(claims);
  const pending = approvals.filter(x=>x.status==="PENDING").length;
  const approved = approvals.filter(x=>x.status==="APPROVED").length;
  const rejected = approvals.filter(x=>x.status==="REJECTED").length;
  const blocked = events.filter(x=>x.decision==="BLOCK").length;
  const allowed = events.filter(x=>x.decision==="ALLOW").length;
  const reviewed = events.filter(x=>x.decision==="REVIEW").length;
  $("totalCount").textContent = allowed + blocked + reviewed;
  $("pendingCount").textContent = pending;
  $("approvedCount").textContent = approved + allowed;
  $("blockedCount").textContent = blocked + rejected;
  $("refreshStatus").textContent = `Updated just now · ${claims.length} submitted claim(s), ${pending} pending approval(s), ${events.length} audit event(s).`;
 } catch(error) {
  console.error(error);
  $("refreshStatus").textContent = `Refresh failed: ${error.message}`;
  alert(`Refresh failed: ${error.message}`);
 } finally {
  if(button) { button.disabled=false; button.textContent="Refresh all data"; }
 }
}

function renderExpenseClaims(claims) {
 $("claimRows").innerHTML=claims.length?`<b>Submitted demo claims</b>`+claims.slice().reverse().map(c=>`<div class="event"><span class="muted">${new Date(c.created_at).toLocaleString()}</span><span><b>${escapeHtml(c.employee_id)} · ${escapeHtml(c.category)}</b><br><span class="muted">${escapeHtml(c.visit_id)} · ${escapeHtml(c.city)}</span></span><span class="status approved">₹${Number(c.amount_inr).toLocaleString("en-IN")}<br><small>${c.receipt_attached?"Receipt attached":"Receipt exception"}</small></span></div>`).join(""):'<div class="empty">No expense claims submitted yet.</div>';
}

function renderAudit(events) {
 $("auditRows").innerHTML = events.length ? events.slice().reverse().map(e => `
  <div class="event">
   <span class="muted">${new Date(e.timestamp).toLocaleString()}</span>
   <span><b>${escapeHtml(e.action)}</b><br><span class="muted">${escapeHtml(e.agent_id || "—")} · ${e.employee_id ? `Employee ${escapeHtml(e.employee_id)} · ${escapeHtml(e.category || "")}` : `Customer ${escapeHtml(e.customer_id || "—")}`} · ${(e.reason_codes||[]).map(escapeHtml).join(", ")}</span></span>
   <span class="status ${String(e.decision).toLowerCase()}">${escapeHtml(e.decision)}${e.executed?" · DONE":""}</span>
  </div>`).join("") : '<div class="empty">No audit events recorded yet.</div>';
}

async function init() {
 await refreshAll();
}
init();
