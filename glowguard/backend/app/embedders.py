"""Pluggable text embedders. Default is offline TF-IDF; sentence-transformers is optional."""
from __future__ import annotations
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from . import config


class TfidfEmbedder:
    def __init__(self, char_ngrams: bool = False):
        if char_ngrams:
            self.v = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        else:
            self.v = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", min_df=1)

    def fit(self, texts):
        return self.v.fit_transform(texts)

    def encode(self, texts):
        return self.v.transform(texts)

    def similarity(self, matrix, q) -> np.ndarray:
        return np.asarray((matrix @ q.T).todense()).ravel()


class STEmbedder:
    def __init__(self, **_):
        from sentence_transformers import SentenceTransformer
        self.m = SentenceTransformer(config.ST_MODEL)
        self.index = None

    def fit(self, texts):
        emb = np.asarray(self.m.encode(list(texts), normalize_embeddings=True), dtype="float32")
        try:
            import faiss
            self.index = faiss.IndexFlatIP(emb.shape[1]); self.index.add(emb)
        except Exception:
            self.index = None
        return emb

    def encode(self, texts):
        return np.asarray(self.m.encode(list(texts), normalize_embeddings=True), dtype="float32")

    def similarity(self, matrix, q) -> np.ndarray:
        return (matrix @ q.T).ravel()


def make_embedder(char_ngrams: bool = False):
    if config.EMBEDDER == "st":
        try:
            return STEmbedder()
        except Exception as e:  # pragma: no cover
            print(f"[glowguard] sentence-transformers unavailable ({e}); falling back to TF-IDF")
    return TfidfEmbedder(char_ngrams=char_ngrams)
