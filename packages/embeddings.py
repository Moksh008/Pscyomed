"""Free multilingual sentence embeddings (sentence-transformers), shared by retrieval and the reward engine.

Loaded lazily on first use; if the model cannot be loaded the callers fall back to lexical methods.
"""
from __future__ import annotations

import logging
import threading
from functools import lru_cache
from typing import List, Optional

import numpy as np

log = logging.getLogger(__name__)


class Embedder:
    def __init__(self, model_name: Optional[str]):
        self.model_name = model_name or None
        self._model = None
        self._failed = not self.model_name
        self._lock = threading.Lock()
        name = (model_name or "").lower()
        self._prefix = "query: " if "e5" in name else ""

    @property
    def available(self) -> bool:
        return not self._failed

    def _load(self):
        if self._model is None and not self._failed:
            with self._lock:
                if self._model is None and not self._failed:
                    try:
                        from sentence_transformers import SentenceTransformer
                        self._model = SentenceTransformer(self.model_name)
                        log.info("Loaded embedding model %s", self.model_name)
                    except Exception as e:  # noqa: BLE001
                        log.warning("Embeddings disabled (%s): %s", self.model_name, str(e)[:200])
                        self._failed = True
        return self._model

    def encode(self, texts: List[str]) -> Optional[np.ndarray]:
        model = self._load()
        if model is None:
            return None
        return np.asarray(model.encode([self._prefix + t for t in texts], normalize_embeddings=True,
                                       batch_size=32, show_progress_bar=False))

    def similarity(self, a: str, b: str) -> Optional[float]:
        e = self.encode([a, b])
        if e is None:
            return None
        return float(max(0.0, min(1.0, float(e[0] @ e[1]))))


@lru_cache(maxsize=4)
def get_embedder(model_name: Optional[str]) -> Embedder:
    return Embedder(model_name)
