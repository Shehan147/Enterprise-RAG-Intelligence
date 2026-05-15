# Postmortem: INC-2024-0412 — Payments API SEV-1

**Classification:** CONFIDENTIAL | **Source:** reports | **Allowed roles:** engineer, executive, auditor

## Summary
On 2024-04-12 during the payroll processing window, payments-api experienced complete unavailability for 48 minutes due to database connection pool exhaustion.

## Root Cause
A misconfigured connection limit (max=50) combined with a surge of batch reconciliation jobs held connections without release.

## Action Items
1. Increase pool size to 100 with monitoring alert at 80% utilization (Owner: Bob Martinez)
2. Add circuit breaker on batch reconciliation path (Owner: platform-team)
3. Run game-day simulation before next payroll window

## Timeline
- 08:14 UTC — Alerts fired (PAGER-OPS)
- 08:47 UTC — Pool size hotfix deployed
- 09:02 UTC — Service restored

Cross-reference: sql/incidents.csv INC-2024-0412, json_logs api_error events on 2024-05-15.
