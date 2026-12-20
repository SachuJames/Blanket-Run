# Blanket Run

Built solo by Sachu James for Winter Hacks (WeMakeDevs), 20 Dec 2026.

Donated blankets sit at collection points. Shelters say what they need, and a volunteer claims a bundle to deliver. The part I spent most time on is the claim itself: two volunteers can tap Claim on the same bundle at the same moment, and someone on a poor connection may retry after a timeout. The app needs to handle both without promising the same blankets twice.

## What the claim logic does

- If several volunteers claim the same bundle at once, one claim succeeds (201) and the rest get a conflict (409).
- Stock goes down once for a successful claim and does not go below zero. The update only applies when there is enough stock (`stock >= qty`), with a database check constraint behind it.
- A retry with the same `idempotencyKey` returns the original claim (200, `idempotentReplay: true`) instead of creating a second claim or taking stock again.

I checked this with a 50-thread race test (1 winner, 49 conflicts, stock went from 40 to 30) and a 20-way parallel HTTP race (1 x 201, 19 x 409, 1 claim, stock 40 to 30). The test suite passed 4/4 locally.

## Demo

- Video: [demo.mp4](demo.mp4) (1:56)
- Writeup: [SUBMISSION-WRITEUP.txt](SUBMISSION-WRITEUP.txt)

## Running it locally

This is a local demo. It uses only the Python 3 standard library, so there is nothing to install.

```bash
python3 app.py   # then open http://localhost:8000
```

On the page, the **Race demo** button has 20 volunteers claim bundle b1 at the same time, so you can see one succeed and the rest get conflicts.

## API

- `GET /api/state` — collection points and stock, shelter needs, bundles, and claims
- `POST /api/claims` — `{bundleId, volunteer, idempotencyKey}`; returns 201, 200 for a replay, or 409 for a conflict
- `POST /api/needs` — `{name, needed}`
- `POST /api/reset` — reseed the demo data

## How a claim stays consistent

Each claim runs as one SQLite transaction. `BEGIN IMMEDIATE` serializes writers, then the code checks the idempotency key, decrements stock only if enough is available, marks the bundle claimed only if it is still unclaimed, inserts the claim, and commits. If any step fails its condition, the whole transaction rolls back, so there are no half-finished claims.

## AWS design, and where it stands

The design is API Gateway (HTTP API) in front of Lambda, with DynamoDB for storage. `lambda_handler.py` has the same claim logic; on DynamoDB the transaction would be a `TransactWriteItems` call with `ConditionExpression: stock >= :qty AND attribute_not_exists(claimed_by)`, plus an idempotency item keyed by `idempotencyKey`. The front end is a single static page that could go on Amplify or S3.

To be clear about the current state: this has **not been deployed to AWS yet**. What runs today is the local Python demo, and the Lambda/DynamoDB side is a design in the repo rather than a live service.

## Limitations

- Local demo only; it is not deployed and is not ready for real shelters or volunteers to use as-is.
- There is no sign-in or account system.
- The collection points, shelters, and stock are seeded example data.
