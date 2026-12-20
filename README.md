# Blanket Run 🧣
Winter Hacks (WeMakeDevs AWS), built 20 Dec 2026.

Donated blankets sit at collection points. Shelters post what they need.
Volunteers claim a bundle and deliver it. The hard part is not the list,
it is the race: two volunteers tap Claim on the same bundle at the same
second, on flaky winter-night networks, and retry when the request times out.

## Core proof
- Simultaneous claims on one bundle: **exactly one succeeds** (201), the rest get 409.
- Stock is decremented **exactly once and never goes negative**
  (conditional update `stock >= qty`, DB check constraint as backstop).
- **Idempotent retry**: same `idempotencyKey` returns the original claim (200,
  `idempotentReplay: true`), never a second claim or second decrement.

Verified by tests (50-thread race) and a live 20-way parallel HTTP race:
1x 201, 19x 409, claims=1, stock 40 to 30.

## Run it (no dependencies, Python 3 stdlib only)
```bash
python3 app.py            # http://localhost:8000
python3 -m unittest discover -s tests -v
```
Open the page, hit **Race demo**: 20 volunteers claim bundle b1 at once.

## API
- `GET /api/state` points (stock), shelter needs, bundles, claims
- `POST /api/claims` `{bundleId, volunteer, idempotencyKey}` returns 201 / 200 replay / 409
- `POST /api/needs` `{name, needed}`
- `POST /api/reset` reseed demo data

## How the atomicity works
One SQLite transaction per claim: `BEGIN IMMEDIATE` serializes writers,
then idempotency lookup, conditional stock decrement, conditional
`claimed_by IS NULL` bundle update, claim insert, commit. Any failed
condition rolls the whole thing back, so partial claims cannot exist.

## AWS architecture (honest status)
Designed for AWS, runnable anywhere: API Gateway (HTTP API) to
Lambda (`lambda_handler.py`, same claim logic) to DynamoDB in production,
where the transaction becomes `TransactWriteItems` with
`ConditionExpression: stock >= :qty AND attribute_not_exists(claimed_by)`
plus an idempotency item keyed by `idempotencyKey`. Front end is one static
page, Amplify/S3-ready. **Not yet deployed to AWS**: no credentials were
used in this build session, so the demo runs locally with identical logic.
Seed data is illustrative (Kochi/Ernakulam/Thrissur), no real shelter data.

## Cut on purpose
No auth, no maps, no notifications. One working claim flow beats five
almost-features. Next: Cognito volunteer login, SNS pickup reminders,
DynamoDB table + Amplify deploy.
