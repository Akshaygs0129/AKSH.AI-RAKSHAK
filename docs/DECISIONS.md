# Architecture decisions — MVP 0.2

1. Keep the existing FastAPI application and in-memory store to minimize migration risk for the buildathon prototype.
2. Treat a valid customer address update as sensitive and return `REVIEW`; never mutate the record at request-submission time.
3. Keep hard policy checks deterministic. Invalid agent, missing customer or mismatched confirmation returns `BLOCK`.
4. Apply customer mutation only inside the atomic approval-resolution operation when the request is still `PENDING` and the reviewer decision is `APPROVE`.
5. Reject repeated approval decisions with HTTP 409.
6. Record submission blocks and human approval/rejection outcomes in the audit trail.
7. This is a local demo only. Persistent storage, authenticated reviewers, identity verification and external tool interception remain future work.
