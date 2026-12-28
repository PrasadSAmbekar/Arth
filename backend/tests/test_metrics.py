from app.metrics import exact_match, token_f1, recall_at_k, reciprocal_rank


def test_answer_normalization():
    assert exact_match("₹125 crore.", "₹125 crore") == 1.0


def test_token_f1():
    assert token_f1("Q4 had ₹38 crore", "Q4 ₹38 crore") > 0.7


def test_retrieval_metrics():
    retrieved = [("a.pdf", 1), ("b.pdf", 3), ("a.pdf", 2)]
    relevant = [("a.pdf", 2), ("b.pdf", 3)]
    assert recall_at_k(retrieved, relevant) == 1.0
    assert reciprocal_rank(retrieved, relevant) == 0.5


def test_anls_and_numeric_relaxed_accuracy():
    from app.metrics import anls, numeric_relaxed_accuracy
    assert anls("INR 125 crore", ["INR 125 crore", "125 crore"]) == 1.0
    assert numeric_relaxed_accuracy("INR 126 crore", ["INR 125 crore"]) == 1.0
    assert numeric_relaxed_accuracy("Q4", ["Retail"]) is None
