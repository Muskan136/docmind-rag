import json, os, secrets, time
from collections import defaultdict

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db
from .rag import Retriever, chunk_text, evaluate_detailed, extractive_answer, read_file, tokenize
from .security import hash_password, make_token, read_token, verify_password

ROOT = os.path.dirname(os.path.dirname(__file__))
MAX_FILE, MAX_DOCS = 5 * 1024 * 1024, 20
app = FastAPI(title="DocMind RAG", version="2.0")
db.init()
_cache, _hits = {}, defaultdict(list)


class Creds(BaseModel):
    username: str = ""
    password: str = ""


def user_out(u):
    return {"id": u["id"], "username": u["username"], "is_guest": bool(u["is_guest"]), "server_key": bool(os.environ.get("ANTHROPIC_API_KEY"))}


def current_user(authorization: str = Header(default="")):
    uid = read_token(authorization.removeprefix("Bearer ").strip()) if authorization else None
    u = db.q("SELECT * FROM users WHERE id=?", (uid,), one=True) if uid else None
    if not u:
        raise HTTPException(401, "Not authenticated")
    return u


def get_kb(u, kid):
    kb = db.q("SELECT * FROM kbs WHERE id=? AND user_id=?", (kid, u["id"]), one=True)
    if not kb:
        raise HTTPException(404, "Knowledge base not found")
    return kb


def add_document(kid, name, text):
    chunks = chunk_text(text, name)
    if not chunks:
        raise HTTPException(400, f"No readable text found in {name}")
    did = db.run("INSERT INTO documents(kb_id,name,n_chunks,n_words) VALUES(?,?,?,?)", (kid, name, len(chunks), len(text.split())))
    with db.conn() as c:
        c.executemany("INSERT INTO chunks(doc_id,kb_id,source,text) VALUES(?,?,?,?)", [(did, kid, name, ch["text"]) for ch in chunks])
    _cache.pop(kid, None)
    return did


def _seed(uid):
    kid = db.run("INSERT INTO kbs(user_id,name) VALUES(?,?)", (uid, "ML Handbook (sample)"))
    with open(os.path.join(ROOT, "sample", "ml_handbook.txt"), encoding="utf-8") as f:
        add_document(kid, "ml_handbook.txt", f.read())
    with open(os.path.join(ROOT, "sample", "eval_set.json"), encoding="utf-8") as f:
        for it in json.load(f):
            db.run("INSERT INTO eval_items(kb_id,q,expect) VALUES(?,?,?)", (kid, it["q"], it["expect"]))


def retriever(kid) -> Retriever:
    rows = db.q("SELECT id,source,text FROM chunks WHERE kb_id=? ORDER BY id", (kid,))
    sig = (len(rows), rows[-1]["id"] if rows else 0)
    if kid in _cache and _cache[kid][0] == sig:
        return _cache[kid][1]
    if not rows:
        raise HTTPException(400, "This knowledge base has no documents yet. Upload one first.")
    try:
        r = Retriever([{"source": x["source"], "text": x["text"]} for x in rows])
    except ValueError:
        raise HTTPException(400, "Documents contain too little text to index")
    _cache[kid] = (sig, r)
    return r


# ---------------------------------------------------------------- auth
def _new_user(name, pw, guest=0):
    uid = db.run("INSERT INTO users(username,pw,is_guest) VALUES(?,?,?)", (name, hash_password(pw), guest))
    _seed(uid)
    return db.q("SELECT * FROM users WHERE id=?", (uid,), one=True)


@app.post("/api/auth/signup")
def signup(c: Creds):
    name = c.username.strip().lower()
    if len(name) < 3 or len(c.password) < 6:
        raise HTTPException(400, "Username needs 3+ chars and password 6+ chars")
    if db.q("SELECT 1 FROM users WHERE username=?", (name,), one=True):
        raise HTTPException(400, "Username already taken")
    u = _new_user(name, c.password)
    return {"token": make_token(u["id"]), "user": user_out(u)}


@app.post("/api/auth/login")
def login(c: Creds):
    u = db.q("SELECT * FROM users WHERE username=?", (c.username.strip().lower(),), one=True)
    if not u or not verify_password(c.password, u["pw"]):
        raise HTTPException(400, "Wrong username or password")
    return {"token": make_token(u["id"]), "user": user_out(u)}


@app.post("/api/auth/demo")
def demo():
    u = _new_user("guest-" + secrets.token_hex(3), secrets.token_hex(8), 1)
    return {"token": make_token(u["id"]), "user": user_out(u)}


@app.get("/api/me")
def me(u=Depends(current_user)):
    return user_out(u)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ------------------------------------------------------ knowledge bases
class KBIn(BaseModel):
    name: str


@app.get("/api/kbs")
def kbs(u=Depends(current_user)):
    return db.q("""SELECT k.*, (SELECT COUNT(*) FROM documents WHERE kb_id=k.id) docs, (SELECT COUNT(*) FROM chunks WHERE kb_id=k.id) chunks,
                   (SELECT COUNT(*) FROM qa WHERE kb_id=k.id) questions FROM kbs k WHERE user_id=? ORDER BY id DESC""", (u["id"],))


@app.post("/api/kbs")
def create_kb(b: KBIn, u=Depends(current_user)):
    name = b.name.strip()[:60]
    if not name:
        raise HTTPException(400, "Name required")
    if len(kbs(u)) >= 10:
        raise HTTPException(400, "Limit of 10 knowledge bases")
    return {"id": db.run("INSERT INTO kbs(user_id,name) VALUES(?,?)", (u["id"], name))}


@app.delete("/api/kbs/{kid}")
def delete_kb(kid: int, u=Depends(current_user)):
    get_kb(u, kid)
    for t in ("chunks", "documents", "qa", "eval_items"):
        db.run(f"DELETE FROM {t} WHERE kb_id=?", (kid,))
    db.run("DELETE FROM kbs WHERE id=?", (kid,))
    _cache.pop(kid, None)
    return {"ok": True}


@app.get("/api/kbs/{kid}")
def kb_detail(kid: int, u=Depends(current_user)):
    kb = get_kb(u, kid)
    return {"kb": kb, "documents": db.q("SELECT * FROM documents WHERE kb_id=? ORDER BY id", (kid,))}


@app.post("/api/kbs/{kid}/documents")
async def upload(kid: int, files: list[UploadFile] = File(...), u=Depends(current_user)):
    get_kb(u, kid)
    added = []
    for f in files:
        name = f.filename or "document.txt"
        if not name.lower().endswith((".pdf", ".txt", ".md")):
            raise HTTPException(400, f"{name}: only PDF, TXT and MD files are supported")
        if db.q("SELECT COUNT(*) n FROM documents WHERE kb_id=?", (kid,), one=True)["n"] >= MAX_DOCS:
            raise HTTPException(400, f"Limit of {MAX_DOCS} documents per knowledge base")
        raw = await f.read()
        if len(raw) > MAX_FILE:
            raise HTTPException(413, f"{name} is larger than 5 MB")
        try:
            text = read_file(name, raw)
        except Exception:
            raise HTTPException(400, f"Could not read {name}")
        added.append(add_document(kid, name, text))
    return {"added": added}


@app.delete("/api/documents/{did}")
def delete_doc(did: int, u=Depends(current_user)):
    d = db.q("SELECT * FROM documents WHERE id=?", (did,), one=True)
    if not d:
        raise HTTPException(404, "Not found")
    get_kb(u, d["kb_id"])
    db.run("DELETE FROM chunks WHERE doc_id=?", (did,))
    db.run("DELETE FROM documents WHERE id=?", (did,))
    _cache.pop(d["kb_id"], None)
    return {"ok": True}


# ------------------------------------------------------------------ ask
class AskIn(BaseModel):
    question: str
    mode: str = "hybrid"
    k: int = 3
    use_llm: bool = True


@app.post("/api/kbs/{kid}/ask")
def ask(kid: int, b: AskIn, u=Depends(current_user), x_api_key: str = Header(default=""), x_model: str = Header(default="")):
    get_kb(u, kid)
    qn = b.question.strip()
    if not qn or len(qn) > 500:
        raise HTTPException(400, "Question must be 1-500 characters")
    if b.mode not in ("hybrid", "bm25", "tfidf"):
        raise HTTPException(400, "Unknown retrieval mode")
    now = time.time()
    _hits[u["id"]] = [t for t in _hits[u["id"]] if now - t < 3600]
    if len(_hits[u["id"]]) >= 120:
        raise HTTPException(429, "Rate limit: 120 questions per hour")
    _hits[u["id"]].append(now)
    t0, k = time.time(), max(1, min(b.k, 8))
    hits = retriever(kid).search(qn, k, b.mode)
    key, atype, answer = x_api_key or os.environ.get("ANTHROPIC_API_KEY", ""), "extractive", None
    if b.use_llm and key:
        try:
            from .llm import llm_answer
            answer, atype = llm_answer(qn, hits, key, x_model or "claude-sonnet-5-5"), "llm"
        except Exception:
            answer = None  # fall back to the extractive answer below
    if answer is None:
        answer = extractive_answer(qn, hits) or "No relevant passage found."
    ms = int((time.time() - t0) * 1000)
    srcs = [{"source": h["source"], "text": h["text"], "score": round(h["score"], 4)} for h in hits]
    terms = sorted(set(tokenize(qn)))
    qid = db.run("INSERT INTO qa(kb_id,question,answer,answer_type,mode,k,sources,terms,latency_ms) VALUES(?,?,?,?,?,?,?,?,?)",
                 (kid, qn, answer, atype, b.mode, k, json.dumps(srcs), json.dumps(terms), ms))
    return {"id": qid, "question": qn, "answer": answer, "answer_type": atype, "sources": srcs, "terms": terms, "latency_ms": ms, "mode": b.mode, "feedback": 0}


@app.get("/api/kbs/{kid}/history")
def history(kid: int, u=Depends(current_user)):
    get_kb(u, kid)
    rows = db.q("SELECT * FROM qa WHERE kb_id=? ORDER BY id DESC LIMIT 50", (kid,))[::-1]
    for r in rows:
        r["sources"], r["terms"] = json.loads(r["sources"]), json.loads(r["terms"])
    return rows


class FB(BaseModel):
    value: int


@app.post("/api/qa/{qid}/feedback")
def feedback(qid: int, b: FB, u=Depends(current_user)):
    row = db.q("SELECT * FROM qa WHERE id=?", (qid,), one=True)
    if not row:
        raise HTTPException(404, "Not found")
    get_kb(u, row["kb_id"])
    db.run("UPDATE qa SET feedback=? WHERE id=?", (1 if b.value > 0 else -1 if b.value < 0 else 0, qid))
    return {"ok": True}


# ----------------------------------------------------------- evaluation
class EvalIn(BaseModel):
    q: str
    expect: str


@app.get("/api/kbs/{kid}/eval")
def eval_items(kid: int, u=Depends(current_user)):
    get_kb(u, kid)
    return db.q("SELECT * FROM eval_items WHERE kb_id=? ORDER BY id", (kid,))


@app.post("/api/kbs/{kid}/eval/items")
def add_eval(kid: int, b: EvalIn, u=Depends(current_user)):
    get_kb(u, kid)
    if not b.q.strip() or not b.expect.strip():
        raise HTTPException(400, "Question and expected phrase are required")
    return {"id": db.run("INSERT INTO eval_items(kb_id,q,expect) VALUES(?,?,?)", (kid, b.q.strip(), b.expect.strip()))}


@app.delete("/api/eval/{eid}")
def del_eval(eid: int, u=Depends(current_user)):
    row = db.q("SELECT * FROM eval_items WHERE id=?", (eid,), one=True)
    if row:
        get_kb(u, row["kb_id"])
        db.run("DELETE FROM eval_items WHERE id=?", (eid,))
    return {"ok": True}


@app.post("/api/kbs/{kid}/eval/run")
def run_eval(kid: int, u=Depends(current_user)):
    get_kb(u, kid)
    items = db.q("SELECT q,expect FROM eval_items WHERE kb_id=?", (kid,))
    if not items:
        raise HTTPException(400, "Add at least one evaluation question first")
    return evaluate_detailed(retriever(kid), items, k=3)


@app.get("/api/kbs/{kid}/stats")
def stats(kid: int, u=Depends(current_user)):
    get_kb(u, kid)
    one = lambda s: db.q(s, (kid,), one=True)
    total = one("SELECT COUNT(*) n, AVG(latency_ms) ms, SUM(feedback=1) up, SUM(feedback=-1) down, SUM(answer_type='llm') llm FROM qa WHERE kb_id=?")
    return {"questions": total["n"], "avg_latency_ms": round(total["ms"] or 0), "up": total["up"] or 0, "down": total["down"] or 0, "llm_answers": total["llm"] or 0,
            "by_mode": db.q("SELECT mode, COUNT(*) n FROM qa WHERE kb_id=? GROUP BY mode", (kid,)),
            "recent": db.q("SELECT question, feedback, answer_type, created FROM qa WHERE kb_id=? ORDER BY id DESC LIMIT 8", (kid,))}


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    return JSONResponse({"detail": "Internal error"}, status_code=500)


app.mount("/", StaticFiles(directory=os.path.join(ROOT, "static"), html=True), name="static")
