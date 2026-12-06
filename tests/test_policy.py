from aksh.policy import evaluate_expense_claim
import unittest
from aksh.policy import evaluate_address_update

class PolicyTests(unittest.TestCase):
    def evaluate(self, **overrides):
        values = dict(
            agent_id="support-agent",
            customer_exists=True,
            new_address="22 River Road",
            customer_confirmed_address="22 River Road",
        )
        values.update(overrides)
        return evaluate_address_update(**values)

    def test_valid_update_requires_human_review(self):
        result = self.evaluate()
        self.assertEqual(result.decision, "REVIEW")
        self.assertIn("HUMAN_APPROVAL_REQUIRED", result.reason_codes)

    def test_blocks_unconfirmed_address(self):
        result = self.evaluate(customer_confirmed_address="Different address")
        self.assertEqual(result.decision, "BLOCK")
        self.assertIn("ADDRESS_NOT_CUSTOMER_CONFIRMED", result.reason_codes)

    def test_blocks_unauthorized_agent(self):
        result = self.evaluate(agent_id="unknown-agent")
        self.assertEqual(result.decision, "BLOCK")
        self.assertIn("AGENT_NOT_AUTHORIZED", result.reason_codes)

    def test_blocks_missing_customer(self):
        result = self.evaluate(customer_exists=False)
        self.assertEqual(result.decision, "BLOCK")
        self.assertIn("CUSTOMER_NOT_FOUND", result.reason_codes)

if __name__ == "__main__":
    unittest.main()

class ExpensePolicyTests(unittest.TestCase):
    from aksh.policy import evaluate_expense_claim

    def evaluate(self, **overrides):
        values = dict(agent_id="gemini-expense-agent", employee_exists=True, visit_completed=True,
                      duplicate=False, amount_inr=500, receipt_attached=True, spoken_readback_confirmed=True)
        values.update(overrides)
        return evaluate_expense_claim(**values)

    def test_valid_claim_is_allowed(self):
        self.assertEqual(self.evaluate().decision, "ALLOW")

    def test_missing_receipt_requires_review(self):
        result = self.evaluate(receipt_attached=False)
        self.assertEqual(result.decision, "REVIEW")
        self.assertIn("RECEIPT_MISSING", result.reason_codes)

    def test_amount_over_auto_limit_requires_review(self):
        self.assertEqual(self.evaluate(amount_inr=5000).decision, "REVIEW")

    def test_duplicate_is_blocked(self):
        result = self.evaluate(duplicate=True)
        self.assertEqual(result.decision, "BLOCK")
        self.assertIn("DUPLICATE_CLAIM", result.reason_codes)

    def test_unverified_agent_is_blocked(self):
        self.assertEqual(self.evaluate(agent_id="rogue-agent").decision, "BLOCK")

    def test_unconfirmed_readback_requires_review(self):
        self.assertEqual(self.evaluate(spoken_readback_confirmed=False).decision, "REVIEW")
