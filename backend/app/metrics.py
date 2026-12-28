import re
import string
from collections import Counter
from typing import Iterable


def normalize_answer(value: str) -> str:
    value = value.lower()
    value = "".join(ch for ch in value if ch not in string.punctuation)
    value = re.sub(r"\b(a|an|the)\b", " ", value)
    return " ".join(value.split())


def exact_match(prediction: str, reference: str) -> float:
    return float(normalize_answer(prediction) == normalize_answer(reference))


def token_f1(prediction: str, reference: str) -> float:
    predicted = normalize_answer(prediction).split()
    expected = normalize_answer(reference).split()
    if not predicted or not expected:
        return float(predicted == expected)
    overlap = Counter(predicted) & Counter(expected)
    common = sum(overlap.values())
    if common == 0:
        return 0.0
    precision = common / len(predicted)
    recall = common / len(expected)
    return 2 * precision * recall / (precision + recall)


def page_key(document_name: str, page_number: int) -> tuple[str, int]:
    return (document_name.casefold(), int(page_number))


def recall_at_k(retrieved: Iterable[tuple[str, int]], relevant: Iterable[tuple[str, int]]) -> float:
    retrieved_set = set(retrieved)
    relevant_set = set(relevant)
    if not relevant_set:
        return 0.0
    return len(retrieved_set & relevant_set) / len(relevant_set)


def reciprocal_rank(retrieved: Iterable[tuple[str, int]], relevant: Iterable[tuple[str, int]]) -> float:
    relevant_set = set(relevant)
    for rank, item in enumerate(retrieved, start=1):
        if item in relevant_set:
            return 1.0 / rank
    return 0.0


def citation_precision_recall(predicted: Iterable[tuple[str, int]], relevant: Iterable[tuple[str, int]]) -> tuple[float, float]:
    predicted_set = set(predicted)
    relevant_set = set(relevant)
    if not predicted_set:
        precision = 0.0
    else:
        precision = len(predicted_set & relevant_set) / len(predicted_set)
    if not relevant_set:
        recall = 0.0
    else:
        recall = len(predicted_set & relevant_set) / len(relevant_set)
    return precision, recall


def levenshtein_distance(left: str, right: str) -> int:
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            current.append(min(
                current[j - 1] + 1,
                previous[j] + 1,
                previous[j - 1] + (left_char != right_char),
            ))
        previous = current
    return previous[-1]


def anls(prediction: str, references: Iterable[str], threshold: float = 0.5) -> float:
    """Average Normalized Levenshtein Similarity, maximized over accepted answers."""
    pred = normalize_answer(prediction)
    best = 0.0
    for reference in references:
        ref = normalize_answer(reference)
        if not pred and not ref:
            score = 1.0
        elif not pred or not ref:
            score = 0.0
        else:
            score = 1.0 - levenshtein_distance(pred, ref) / max(len(pred), len(ref))
            if score < threshold:
                score = 0.0
        best = max(best, score)
    return best


def numeric_relaxed_accuracy(prediction: str, references: Iterable[str], tolerance: float = 0.05) -> float | None:
    """ChartQA-style numeric relaxed accuracy; returns None for non-numeric targets."""
    number_pattern = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")

    def numbers(value: str) -> list[float]:
        found = []
        for raw in number_pattern.findall(value):
            try:
                found.append(float(raw.replace(",", "")))
            except ValueError:
                continue
        return found

    predicted = numbers(prediction)
    expected_candidates = [number for ref in references for number in numbers(ref)]
    if not predicted or not expected_candidates:
        return None
    for predicted_value in predicted:
        for expected_value in expected_candidates:
            if abs(predicted_value - expected_value) <= tolerance * max(abs(expected_value), 1e-9):
                return 1.0
    return 0.0
