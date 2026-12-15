import io, json, math, re
from collections import Counter
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

STOP = set("a an the is are was were of to in on for and or how what why which does do i my it its be by with as at from that this can should when".split())


def tokenize(text):
    return [w for w in re.findall(r"[a-z0-9\-]+", text.lower()) if w not in STOP]


def read_file(name, data: bytes) -> str:
    if name.lower().endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    return data.decode("utf-8", errors="ignore")


def chunk_text(text, source, size=90, overlap=25):
    """Paragraph-aware word chunking with overlap."""
    chunks = []
    for para in [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]:
        words = para.split()
        step = size - overlap
        for i in range(0, max(len(words), 1), step):
            piece = " ".join(words[i:i + size])
            if piece:
                chunks.append({"source": source, "text": piece})
            if i + size >= len(words):
                break
    return chunks


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(tokenize(d)) for d in docs]
        self.len = [sum(t.values()) for t in self.tf]
        self.N, self.avg = len(docs), max(sum(self.len) / max(len(docs), 1), 1)
        self.df = Counter(w for t in self.tf for w in t)

    def scores(self, q):
        out = np.zeros(self.N)
        for w in tokenize(q):
            if w not in self.df:
                continue
            idf = math.log(1 + (self.N - self.df[w] + 0.5) / (self.df[w] + 0.5))
            for i, tf in enumerate(self.tf):
                if w in tf:
                    out[i] += idf * tf[w] * (self.k1 + 1) / (tf[w] + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return out


class Retriever:
    def __init__(self, chunks):
        self.chunks = chunks
        texts = [c["text"] for c in chunks]
        self.vec = TfidfVectorizer(tokenizer=tokenize, lowercase=False, ngram_range=(1, 2), token_pattern=None)
        self.mat = self.vec.fit_transform(texts)
        self.bm25 = BM25(texts)

    def search(self, q, k=3, mode="hybrid"):
        tfidf = (self.mat @ self.vec.transform([q]).T).toarray().ravel()
        bm = self.bm25.scores(q)
        if mode == "tfidf":
            score = tfidf
        elif mode == "bm25":
            score = bm
        else:  # reciprocal rank fusion
            score = np.zeros(len(self.chunks))
            for s in (tfidf, bm):
                for rank, i in enumerate(np.argsort(-s)):
                    score[i] += 1 / (60 + rank + 1)
        order = np.argsort(-score)[:k]
        return [{**self.chunks[i], "score": float(score[i])} for i in order]


def extractive_answer(q, hits, n=2):
    qt = set(tokenize(q))
    sents = [s for h in hits[:2] for s in re.split(r"(?<=[.!?])\s+", h["text"])]
    ranked = sorted(sents, key=lambda s: -len(qt & set(tokenize(s))))
    return " ".join(ranked[:n])


def evaluate(retriever, eval_set, k=3):
    res = {}
    for mode in ("tfidf", "bm25", "hybrid"):
        hits, rr = 0, 0.0
        for item in eval_set:
            found = [item["expect"] in h["text"].lower() for h in retriever.search(item["q"], k, mode)]
            hits += any(found)
            rr += 1 / (found.index(True) + 1) if any(found) else 0
        res[mode] = {"hit@%d" % k: hits / len(eval_set), "MRR": rr / len(eval_set)}
    return res


def load_eval(path="eval_set.json"):
    return json.load(open(path, encoding="utf-8"))


def evaluate_detailed(retriever, eval_set, k=3):
    """Per-question rank of the first relevant chunk for each retrieval mode, plus aggregates."""
    modes, per_q = ("tfidf", "bm25", "hybrid"), []
    agg = {m: {"hits": 0, "rr": 0.0} for m in modes}
    for item in eval_set:
        row = {"q": item["q"], "expect": item["expect"], "ranks": {}}
        for m in modes:
            found = [item["expect"].lower() in h["text"].lower() for h in retriever.search(item["q"], k, m)]
            rank = found.index(True) + 1 if any(found) else None
            row["ranks"][m] = rank
            agg[m]["hits"] += rank is not None
            agg[m]["rr"] += 1 / rank if rank else 0
        per_q.append(row)
    n = max(len(eval_set), 1)
    summary = {m: {f"hit@{k}": agg[m]["hits"] / n, "mrr": agg[m]["rr"] / n} for m in modes}
    return {"k": k, "n": len(eval_set), "summary": summary, "questions": per_q}
