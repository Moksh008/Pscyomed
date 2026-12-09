"""Cultural knowledge base with BM25 retrieval and metadata filtering (PRD §9-10).

Retrieval is lexical (BM25 over English + Devanagari tokens) so it runs anywhere without GPU or
network access. Documents can be added at runtime (e.g. from the KnowledgeDocument table).
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

CORPUS_PATH = Path(__file__).with_name("corpus.json")
TOKEN = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be", "being", "that", "it",
        "as", "with", "by", "at", "from", "this", "these", "so", "if", "not", "you", "your", "i", "have", "has",
        "feeling", "about", "things", "too", "much", "may", "can", "should"}
LANGUAGE_AGNOSTIC = {"multilingual", "english"}


def _stem(tok: str) -> str:
    if not tok.isascii() or len(tok) <= 4:
        return tok
    for suf in ("ingly", "ness", "ment", "ing", "ies", "ied", "ed", "ly", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            return tok[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
    return tok


def tokenize(text: str) -> List[str]:
    return [_stem(t) for t in (m.group(0).lower() for m in TOKEN.finditer(text or "")) if t not in STOP]


class CulturalKnowledgeBase:
    k1 = 1.4
    b = 0.75

    def __init__(self, documents: Optional[Iterable[Dict[str, Any]]] = None, load_default: bool = True,
                 embedder: Any = None):
        self.embedder = embedder  # optional packages.embeddings.Embedder for hybrid (BM25 + dense) retrieval
        self.corpus: List[Dict[str, Any]] = []
        if load_default:
            self.corpus.extend(json.loads(CORPUS_PATH.read_text(encoding="utf-8")))
        if documents:
            self.corpus.extend(documents)
        self._reindex()

    def _reindex(self) -> None:
        self._doc_tokens: List[Counter] = []
        df: Counter = Counter()
        for doc in self.corpus:
            toks = tokenize(" ".join([doc.get("title", ""), doc.get("content", ""), doc.get("domain") or "",
                                      " ".join(doc.get("keywords", [])) * 2]))
            c = Counter(toks)
            self._doc_tokens.append(c)
            df.update(c.keys())
        n = max(1, len(self.corpus))
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        lengths = [sum(c.values()) for c in self._doc_tokens] or [1]
        self._avgdl = sum(lengths) / len(lengths)
        self._doc_vecs = None  # dense vectors computed lazily on first hybrid search

    def add_documents(self, docs: Iterable[Dict[str, Any]]) -> None:
        known = {d["id"] for d in self.corpus}
        for d in docs:
            if d["id"] in known:
                self.corpus = [d if x["id"] == d["id"] else x for x in self.corpus]
            else:
                self.corpus.append(d)
        self._reindex()

    def remove_document(self, doc_id: str) -> None:
        self.corpus = [d for d in self.corpus if d["id"] != doc_id]
        self._reindex()

    def get(self, doc_id: str) -> Optional[Dict[str, Any]]:
        return next((d for d in self.corpus if d["id"] == doc_id), None)

    def search(self, query: str, target_language: Optional[str] = None, target_population: Optional[str] = None,
               domain: Optional[str] = None, source_type: Optional[str] = None, top_k: int = 4,
               min_score: float = 0.0) -> List[Dict[str, Any]]:
        q = tokenize(query)
        if domain:
            q += tokenize(domain)
        dense = self._dense_scores(f"{query} {domain or ''}")
        results = []
        for i, (doc, tf) in enumerate(zip(self.corpus, self._doc_tokens)):
            lang = (doc.get("language") or "").lower()
            if target_language and lang not in LANGUAGE_AGNOSTIC and lang != target_language.lower():
                continue
            if source_type and doc.get("source_type") != source_type:
                continue
            dl = sum(tf.values())
            score = 0.0
            for t in q:
                f = tf.get(t, 0)
                if f:
                    score += self._idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self._avgdl))
            if dense is not None:
                dense_i = float(dense[i])
                # hybrid: dense similarity rescues cross-lingual / paraphrase matches that share no tokens
                if score <= 0 and dense_i < 0.8:
                    continue
                score = score + dense_i * 4.0
            elif score <= 0:
                continue
            # metadata boosts: exact language match and population overlap
            if target_language and lang == target_language.lower():
                score *= 1.15
            if target_population and doc.get("population"):
                if set(tokenize(target_population)) & set(tokenize(doc["population"])):
                    score *= 1.1
            if score > min_score:
                results.append((score, doc))
        results.sort(key=lambda x: x[0], reverse=True)
        if dense is not None:
            results = [r for r in results if r[0] > 0]
        top = results[:top_k]
        max_s = top[0][0] if top else 1.0
        return [{**doc, "relevance": round(float(s / max_s), 3), "score": round(float(s), 3)} for s, doc in top]

    def _dense_scores(self, query: str):
        """Cosine similarity of the query to every document, min-max scaled to [0, 1]; None if unavailable."""
        if self.embedder is None or not getattr(self.embedder, "available", False) or not self.corpus:
            return None
        if self._doc_vecs is None:
            vecs = self.embedder.encode([f"{d.get('title', '')}. {d.get('content', '')}" for d in self.corpus])
            if vecs is None:
                return None
            self._doc_vecs = vecs
        qv = self.embedder.encode([query])
        if qv is None:
            return None
        sims = self._doc_vecs @ qv[0]
        lo, hi = float(sims.min()), float(sims.max())
        return ((sims - lo) / (hi - lo)) if hi > lo else sims * 0
