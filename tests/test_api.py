import unittest
from fastapi.testclient import TestClient
from aksh.api import app
from aksh import store

class ApiTests(unittest.TestCase):
    def setUp(self):
        store.reset_demo_data()
        self.client = TestClient(app)

    def submit(self, **overrides):
        payload = {
            "agent_id": "support-agent",
            "customer_id": "C101",
            "new_address": "22 River Road",
            "customer_confirmed_address": "22 River Road",
        }
        payload.update(overrides)
        return self.client.post("/agent/actions/update-address", json=payload)


    def test_simulator_allows_read_only_action(self):
        response = self.client.post("/simulator/run", json={"scenario":"trusted_read", "customer_id":"C101"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["decision"], "ALLOW")
        self.assertFalse(response.json()["executed"])

    def test_simulator_sensitive_action_enters_review_queue(self):
        response = self.client.post("/simulator/run", json={"scenario":"sensitive_update", "customer_id":"C101"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["decision"], "REVIEW")
        self.assertIsNotNone(response.json()["approval_id"])
        self.assertEqual(store.get_customer("C101")["address"], "12 Lake Road")

    def test_simulator_blocks_unauthorized_agent(self):
        response = self.client.post("/simulator/run", json={"scenario":"unauthorized_agent", "customer_id":"C101"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["decision"], "BLOCK")
        self.assertEqual(self.client.get("/approvals").json(), [])

    def test_dashboard_is_served(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Human approval center", response.text)
        self.assertIn("Refresh all data", response.text)
        self.assertIn("async function refreshAll()", response.text)
        self.assertNotIn("Live agent simulator", response.text)

    def test_valid_action_enters_pending_queue_without_mutation(self):
        response = self.submit()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["decision"], "REVIEW")
        self.assertFalse(response.json()["executed"])
        self.assertEqual(store.get_customer("C101")["address"], "12 Lake Road")
        approvals = self.client.get("/approvals").json()
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]["status"], "PENDING")

    def test_approval_executes_and_updates_customer(self):
        approval_id = self.submit().json()["approval_id"]
        response = self.client.post(f"/approvals/{approval_id}/decision", json={
            "decision": "APPROVE", "reviewer": "admin-1", "comment": "Verified"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "APPROVED")
        self.assertEqual(store.get_customer("C101")["address"], "22 River Road")

    def test_rejection_does_not_update_customer(self):
        approval_id = self.submit().json()["approval_id"]
        response = self.client.post(f"/approvals/{approval_id}/decision", json={
            "decision": "REJECT", "reviewer": "admin-1", "comment": "Not verified"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "REJECTED")
        self.assertEqual(store.get_customer("C101")["address"], "12 Lake Road")

    def test_cannot_resolve_same_request_twice(self):
        approval_id = self.submit().json()["approval_id"]
        first = self.client.post(f"/approvals/{approval_id}/decision", json={"decision":"APPROVE"})
        second = self.client.post(f"/approvals/{approval_id}/decision", json={"decision":"REJECT"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)

    def test_blocked_action_never_enters_approval_queue(self):
        response = self.submit(agent_id="unknown-agent")
        self.assertEqual(response.json()["decision"], "BLOCK")
        self.assertEqual(self.client.get("/approvals").json(), [])
        self.assertEqual(store.get_customer("C101")["address"], "12 Lake Road")

    def test_missing_customer_is_blocked(self):
        response = self.submit(customer_id="C999")
        self.assertEqual(response.json()["decision"], "BLOCK")
        self.assertIn("CUSTOMER_NOT_FOUND", response.json()["reason_codes"])



class ExpenseApiTests(unittest.TestCase):
    def setUp(self):
        store.reset_demo_data()
        self.client = TestClient(app)

    def expense(self, **overrides):
        payload = {"agent_id":"gemini-expense-agent", "employee_id":"E101", "visit_id":"V-BLR-001",
                   "city":"Bengaluru", "category":"TRAVEL", "amount_inr":500,
                   "receipt_attached":True, "spoken_readback_confirmed":True,
                   "idempotency_key":"demo-key-0001"}
        payload.update(overrides)
        return self.client.post("/agent/actions/expense-claim", json=payload)

    def test_expense_claim_allow_creates_claim(self):
        response = self.expense()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["decision"], "ALLOW")
        self.assertTrue(response.json()["executed"])
        self.assertEqual(len(self.client.get("/expense-claims").json()), 1)

    def test_expense_missing_receipt_review_does_not_create_claim(self):
        response = self.expense(receipt_attached=False, idempotency_key="demo-key-0002")
        self.assertEqual(response.json()["decision"], "REVIEW")
        self.assertEqual(self.client.get("/expense-claims").json(), [])
        self.assertEqual(len(self.client.get("/approvals").json()), 1)

    def test_review_approval_creates_claim(self):
        response = self.expense(receipt_attached=False, idempotency_key="demo-key-0003")
        approval_id = response.json()["approval_id"]
        denied = self.client.post(f"/approvals/{approval_id}/decision", json={"decision":"APPROVE", "reviewer":"manager-1"})
        self.assertEqual(denied.status_code, 409)
        self.assertIn("explicitly authorized", denied.json()["detail"])
        approved = self.client.post(f"/approvals/{approval_id}/decision", json={"decision":"APPROVE", "reviewer":"manager-1", "comment":"Receipt unavailable; exception reviewed", "authorize_receipt_exception":True})
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["status"], "APPROVED")
        self.assertTrue(approved.json()["executed"])
        self.assertTrue(approved.json()["claim_id"])
        self.assertEqual(len(self.client.get("/expense-claims").json()), 1)

    def test_missing_readback_cannot_be_approved(self):
        response = self.expense(receipt_attached=True, spoken_readback_confirmed=False, idempotency_key="demo-key-0010")
        approval_id = response.json()["approval_id"]
        approved = self.client.post(f"/approvals/{approval_id}/decision", json={"decision":"APPROVE", "reviewer":"manager-1"})
        self.assertEqual(approved.status_code, 409)
        self.assertIn("read-back confirmation is missing", approved.json()["detail"])
        self.assertEqual(self.client.get("/expense-claims").json(), [])

    def test_pending_claim_cannot_be_duplicated(self):
        first = self.expense(receipt_attached=False, idempotency_key="demo-key-0011")
        self.assertEqual(first.json()["decision"], "REVIEW")
        second = self.expense(receipt_attached=False, idempotency_key="demo-key-0012")
        self.assertEqual(second.json()["decision"], "BLOCK")
        self.assertIn("DUPLICATE_CLAIM", second.json()["reason_codes"])

    def test_expense_duplicate_is_blocked(self):
        self.assertEqual(self.expense().json()["decision"], "ALLOW")
        duplicate = self.expense(idempotency_key="demo-key-0004")
        self.assertEqual(duplicate.json()["decision"], "BLOCK")
        self.assertIn("DUPLICATE_CLAIM", duplicate.json()["reason_codes"])


    def test_different_category_for_same_visit_is_not_duplicate(self):
        first = self.expense(category="TRAVEL", idempotency_key="cat-travel-001")
        self.assertEqual(first.json()["decision"], "ALLOW")
        second = self.expense(category="MEALS", idempotency_key="cat-meals-001")
        self.assertEqual(second.json()["decision"], "ALLOW")
        self.assertEqual(len(self.client.get("/expense-claims").json()), 2)

    def test_review_is_written_to_audit_and_can_be_refreshed(self):
        response = self.expense(amount_inr=5000, idempotency_key="review-audit-001")
        self.assertEqual(response.json()["decision"], "REVIEW")
        self.assertFalse(response.json()["executed"])
        audit = self.client.get("/audit").json()
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["decision"], "REVIEW")
        self.assertEqual(audit[0]["category"], "TRAVEL")
        self.assertEqual(len(self.client.get("/approvals").json()), 1)
        self.assertEqual(self.client.get("/expense-claims").json(), [])

    def test_idempotent_retry_does_not_create_second_claim(self):
        first = self.expense()
        second = self.expense()
        self.assertEqual(first.json()["claim"]["claim_id"], second.json()["claim"]["claim_id"])
        self.assertTrue(second.json()["idempotent_replay"])
        self.assertEqual(len(self.client.get("/expense-claims").json()), 1)


if __name__ == "__main__":
    unittest.main()
