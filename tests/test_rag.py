import os
from app.rag import Retriever, chunk_text, evaluate, load_eval

ROOT = os.path.dirname(os.path.dirname(__file__))
TEXT = open(os.path.join(ROOT, "sample", "ml_handbook.txt"), encoding="utf-8").read()
R = Retriever(chunk_text(TEXT, "ml_handbook.txt"))


def test_chunking_nonempty_and_sized():
    assert len(R.chunks) >= 10 and all(len(c["text"].split()) <= 90 for c in R.chunks)


def test_search_returns_relevant_chunk():
    assert "imbalanced" in R.search("Why is accuracy misleading for fraud detection?", 3)[0]["text"].lower()


def test_hybrid_quality_floor():
    assert evaluate(R, load_eval(os.path.join(ROOT, "sample", "eval_set.json")))["hybrid"]["hit@3"] >= 0.75
