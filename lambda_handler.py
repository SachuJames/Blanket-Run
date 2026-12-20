"""AWS Lambda adapter: same claim logic behind API Gateway.
Deploy: Lambda (python3.12) + API Gateway HTTP API, env BLANKET_DB=/tmp/blanket.db
for demo; production swaps SQLite for DynamoDB conditional writes:
UpdateItem ConditionExpression='stock>=:q AND attribute_not_exists(claimed_by)'
plus a TransactWriteItems idempotency record keyed by idempotencyKey."""
import json, app
app.init()
def handler(event, context):
    body = json.loads(event.get("body") or "{}")
    path = event.get("rawPath", "/")
    if path.endswith("/api/claims"):
        code, obj = app.claim(body.get("bundleId"), body.get("volunteer"), body.get("idempotencyKey"))
    elif path.endswith("/api/state"):
        code, obj = 200, app.state()
    else:
        code, obj = 404, {"error": "not found"}
    return {"statusCode": code, "headers": {"Content-Type": "application/json"}, "body": json.dumps(obj)}
