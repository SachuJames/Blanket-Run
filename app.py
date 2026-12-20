"""Blanket Run: atomic blanket-bundle claims. Python stdlib only.
Run: python3 app.py  -> http://localhost:8000
Atomicity: SQLite BEGIN IMMEDIATE transaction + conditional stock check +
UNIQUE idempotency_key. Exactly one claim wins a bundle; stock never negative;
retry with same idempotency key returns the original claim.
AWS mapping (see README): API Gateway -> Lambda (this handler logic),
DynamoDB conditional write ConditionExpression stock>=qty + idempotency item.
"""
import json, os, sqlite3, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.environ.get("BLANKET_DB", os.path.join(os.path.dirname(__file__), "blanket.db"))
_lock = threading.Lock()

SEED_POINTS = [("cp1","Kochi Community Hall",40),("cp2","Ernakulam Library",25),("cp3","Thrissur School Gym",30)]
SEED_NEEDS = [("sh1","Kochi Night Shelter",18),("sh2","Ernakulam Old Age Home",12),("sh3","Thrissur Relief Camp",20)]
SEED_BUNDLES = [("b1","cp1","sh1",10),("b2","cp1","sh2",8),("b3","cp2","sh2",6),("b4","cp3","sh3",12)]

def db():
    c = sqlite3.connect(DB, timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    return c

def init(reset=False):
    with _lock:
        c = db()
        if reset:
            c.executescript("DROP TABLE IF EXISTS claims;DROP TABLE IF EXISTS bundles;DROP TABLE IF EXISTS points;DROP TABLE IF EXISTS needs;")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS points(id TEXT PRIMARY KEY,name TEXT,stock INTEGER CHECK(stock>=0));
        CREATE TABLE IF NOT EXISTS needs(id TEXT PRIMARY KEY,name TEXT,needed INTEGER);
        CREATE TABLE IF NOT EXISTS bundles(id TEXT PRIMARY KEY,point_id TEXT,shelter_id TEXT,qty INTEGER,claimed_by TEXT);
        CREATE TABLE IF NOT EXISTS claims(id TEXT PRIMARY KEY,bundle_id TEXT,volunteer TEXT,idempotency_key TEXT UNIQUE,created TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        if c.execute("SELECT COUNT(*) FROM points").fetchone()[0]==0:
            c.executemany("INSERT INTO points VALUES(?,?,?)",SEED_POINTS)
            c.executemany("INSERT INTO needs VALUES(?,?,?)",SEED_NEEDS)
            c.executemany("INSERT INTO bundles VALUES(?,?,?,?,NULL)",SEED_BUNDLES)
        c.close()

def state():
    c=db()
    s={"points":[dict(r) for r in c.execute("SELECT * FROM points")],
       "needs":[dict(r) for r in c.execute("SELECT * FROM needs")],
       "bundles":[dict(r) for r in c.execute("SELECT * FROM bundles")],
       "claims":[dict(r) for r in c.execute("SELECT * FROM claims ORDER BY created")]}
    c.close(); return s

def claim(bundle_id, volunteer, idem):
    """Atomic claim. Returns (status_code, dict)."""
    if not bundle_id or not volunteer or not idem:
        return 400, {"error":"bundleId, volunteer, idempotencyKey required"}
    c=db()
    try:
        c.execute("BEGIN IMMEDIATE")  # serializes writers: the race gate
        prev=c.execute("SELECT * FROM claims WHERE idempotency_key=?",(idem,)).fetchone()
        if prev:
            c.execute("COMMIT")
            return 200, {"ok":True,"idempotentReplay":True,"claim":dict(prev)}
        b=c.execute("SELECT * FROM bundles WHERE id=?",(bundle_id,)).fetchone()
        if not b:
            c.execute("ROLLBACK"); return 404,{"error":"bundle not found"}
        if b["claimed_by"]:
            c.execute("ROLLBACK"); return 409,{"error":"already claimed","claimedBy":b["claimed_by"]}
        # Conditional decrement: fails (rowcount 0) if stock would go negative
        cur=c.execute("UPDATE points SET stock=stock-? WHERE id=? AND stock>=?",(b["qty"],b["point_id"],b["qty"]))
        if cur.rowcount==0:
            c.execute("ROLLBACK"); return 409,{"error":"insufficient stock"}
        cur=c.execute("UPDATE bundles SET claimed_by=? WHERE id=? AND claimed_by IS NULL",(volunteer,bundle_id))
        if cur.rowcount==0:
            c.execute("ROLLBACK"); return 409,{"error":"already claimed"}
        cid=str(uuid.uuid4())[:8]
        c.execute("INSERT INTO claims(id,bundle_id,volunteer,idempotency_key) VALUES(?,?,?,?)",(cid,bundle_id,volunteer,idem))
        c.execute("COMMIT")
        return 201, {"ok":True,"claim":{"id":cid,"bundle_id":bundle_id,"volunteer":volunteer}}
    finally:
        c.close()

def add_need(name, needed):
    nid="sh"+uuid.uuid4().hex[:6]; c=db()
    c.execute("INSERT INTO needs VALUES(?,?,?)",(nid,name,int(needed))); c.close()
    return {"id":nid,"name":name,"needed":int(needed)}

UI = open(os.path.join(os.path.dirname(__file__),"index.html")).read() if os.path.exists(os.path.join(os.path.dirname(__file__),"index.html")) else "<h1>Blanket Run</h1>"

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send_json(self,code,obj):
        body=json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path=="/api/state": self.send_json(200,state())
        elif self.path=="/health": self.send_json(200,{"ok":True})
        else:
            body=UI.encode(); self.send_response(200); self.send_header("Content-Type","text/html"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        n=int(self.headers.get("Content-Length",0)); data=json.loads(self.rfile.read(n) or b"{}")
        if self.path=="/api/claims":
            code,obj=claim(data.get("bundleId"),data.get("volunteer"),data.get("idempotencyKey")); self.send_json(code,obj)
        elif self.path=="/api/needs":
            self.send_json(201,add_need(data.get("name","Shelter"),data.get("needed",10)))
        elif self.path=="/api/reset":
            init(reset=True); self.send_json(200,{"ok":True})
        else: self.send_json(404,{"error":"not found"})

if __name__=="__main__":
    init(); port=int(os.environ.get("PORT",8000))
    print(f"Blanket Run on http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0",port),H).serve_forever()
