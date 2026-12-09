import math
import re
from collections import Counter
from typing import Dict, List, Sequence, Tuple

_TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]+")


def tokenize(text: str) -> List[str]:
    """Technical-term preserving tokenizer (retains d_model, v1.0, etc.)."""
    return [t.lower() for t in _TOKEN_RE.findall(text)]


def bm25_rank(query: str, docs: Sequence[str], k1: float = 1.5, b: float = 0.75) -> List[Tuple[int, float]]:
    """Return [(doc_idx, score), ...] sorted descending by BM25 score."""
    if not docs:
        return []
    q_tokens = tokenize(query)
    tokenized_docs = [tokenize(d) for d in docs]
    avgdl = sum(len(d) for d in tokenized_docs) / max(len(tokenized_docs), 1)
    n_docs = len(tokenized_docs)

    df: Counter = Counter()
    for d in tokenized_docs:
        df.update(set(d))

    scores: List[Tuple[int, float]] = []
    for idx, doc_tokens in enumerate(tokenized_docs):
        tf = Counter(doc_tokens)
        dl = len(doc_tokens)
        score = 0.0
        for qt in q_tokens:
            if qt not in tf:
                continue
            idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            freq = tf[qt]
            denom = freq + k1 * (1.0 - b + b * (dl / max(avgdl, 1.0)))
            score += idf * ((freq * (k1 + 1.0)) / max(denom, 1e-9))
        scores.append((idx, score))

    scores.sort(key=lambda x: x[1], reverse=True)
    return scores


def reciprocal_rank_fusion(ranked_lists: Sequence[Sequence[str]], k: int = 60) -> List[Tuple[str, float]]:
    """Fuse multiple ranked ID lists using RRF (k=60)."""
    rrf_scores: Dict[str, float] = {}
    for rlist in ranked_lists:
        for rank, doc_id in enumerate(rlist, start=1):
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
