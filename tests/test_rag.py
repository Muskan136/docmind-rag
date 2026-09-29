import os, sys
ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)
from rag import chunk_text, Retriever, evaluate, load_eval

TEXT = open(os.path.join(ROOT, "sample_docs", "ml_handbook.txt"), encoding="utf-8").read()
R = Retriever(chunk_text(TEXT, "ml_handbook.txt"))


def test_chunking_nonempty_and_sized():
    assert len(R.chunks) >= 10 and all(len(c["text"].split()) <= 90 for c in R.chunks)


def test_search_returns_relevant_chunk():
    top = R.search("Why is accuracy misleading for fraud detection?", 3)[0]["text"].lower()
    assert "imbalanced" in top


def test_hybrid_quality_floor():
    res = evaluate(R, load_eval(os.path.join(ROOT, "eval_set.json")))
    assert res["hybrid"]["hit@3"] >= 0.75
