"""Pluggable embedding backends for WaxGraph.

Zero-dependency default:
  - `tfidf`: Pure-NumPy log-TF-IDF + truncated SVD (Latent Semantic Analysis). Runs offline in <1s with zero API keys.
Optional real neural embeddings (still zero extra Python dependencies via stdlib urllib):
  - `ollama`: Local Ollama /api/embed (e.g. nomic-embed-text, bge-m3)
  - `openai`: Any OpenAI-compatible /v1/embeddings endpoint
  - `npz`:    Load precomputed document vectors from a .npz file (`paths`, `doc_vecs_f16` or `vectors`)
"""
from __future__ import annotations

import json
import math
import os
import urllib.request
from collections import Counter

import numpy as np

from .scanner import DocRecord, tokenize


def _l2_normalize(M: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(M, axis=1, keepdims=True)
    return (M / np.maximum(norms, 1e-12)).astype(np.float32)


def embed_tfidf_svd(docs: list[DocRecord], max_dim: int = 128, max_vocab: int = 8000) -> tuple[np.ndarray, dict]:
    """Pure-NumPy bilingual TF-IDF + truncated SVD document embeddings."""
    n = len(docs)
    if n == 0:
        return np.zeros((0, 1), dtype=np.float32), {"backend": "tfidf", "dim": 0}
    doc_toks = [tokenize(f"{d.title} {d.title} {' '.join(d.aliases)} {' '.join(d.tags)} {d.text[:6000]}") for d in docs]
    df: Counter[str] = Counter()
    for toks in doc_toks:
        df.update(set(toks))

    # Keep informative terms (exclude hapax legomena if corpus is large enough)
    min_df = 2 if n >= 30 else 1
    vocab_items = [(t, c) for t, c in df.items() if c >= min_df]
    vocab_items.sort(key=lambda x: (-x[1], x[0]))
    vocab_items = vocab_items[:max_vocab]
    vocab = {t: i for i, (t, _) in enumerate(vocab_items)}
    V_dim = len(vocab)
    if V_dim == 0:
        return np.eye(n, min(n, 8), dtype=np.float32), {"backend": "tfidf", "dim": min(n, 8)}

    X = np.zeros((n, V_dim), dtype=np.float32)
    for r, toks in enumerate(doc_toks):
        tf = Counter(toks)
        for t, cnt in tf.items():
            c_idx = vocab.get(t)
            if c_idx is not None:
                idf = math.log((n + 1.0) / (df[t] + 0.5)) + 1.0
                X[r, c_idx] = (1.0 + math.log(cnt)) * idf
    X = _l2_normalize(X)

    # Truncated SVD via Gram eigendecomposition (fast when n <= V_dim)
    dim = min(max_dim, n - 1 if n > 1 else 1, V_dim)
    if n <= V_dim:
        G = (X @ X.T).astype(np.float64)
        eigvals, eigvecs = np.linalg.eigh(G)
        order = np.argsort(-eigvals)[:dim]
        vals = np.maximum(eigvals[order], 1e-12)
        U = eigvecs[:, order]
        E = (U * np.sqrt(vals)[None, :]).astype(np.float32)
    else:
        U, S, _ = np.linalg.svd(X.astype(np.float64), full_matrices=False)
        E = (U[:, :dim] * S[:dim][None, :]).astype(np.float32)
    return _l2_normalize(E), {"backend": "tfidf-svd", "dim": int(E.shape[1]), "vocab": V_dim}


def embed_ollama(
    docs: list[DocRecord],
    model: str = "nomic-embed-text",
    base_url: str = "http://127.0.0.1:11434",
    batch_size: int = 32,
) -> tuple[np.ndarray, dict]:
    """Embed documents via local Ollama /api/embed endpoint (stdlib urllib)."""
    url = base_url.rstrip("/") + "/api/embed"
    vecs: list[list[float]] = []
    texts = [f"{d.title}\n{d.text[:3000]}" for d in docs]
    for i in range(0, len(texts), batch_size):
        payload = json.dumps({"model": model, "input": texts[i : i + batch_size]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        vecs.extend(data["embeddings"])
    E = _l2_normalize(np.asarray(vecs, dtype=np.float32))
    return E, {"backend": f"ollama:{model}", "dim": int(E.shape[1])}


def embed_openai(
    docs: list[DocRecord],
    model: str = "text-embedding-3-small",
    base_url: str = "https://api.openai.com/v1",
    api_key: str | None = None,
    batch_size: int = 64,
) -> tuple[np.ndarray, dict]:
    """Embed documents via any OpenAI-compatible /embeddings endpoint (stdlib urllib)."""
    key = api_key or os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise RuntimeError("OPENAI_API_KEY is required for --embedder openai")
    url = base_url.rstrip("/") + "/embeddings"
    vecs: list[list[float]] = []
    texts = [f"{d.title}\n{d.text[:3000]}" for d in docs]
    for i in range(0, len(texts), batch_size):
        payload = json.dumps({"model": model, "input": texts[i : i + batch_size]}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        items = sorted(data["data"], key=lambda x: x["index"])
        vecs.extend(it["embedding"] for it in items)
    E = _l2_normalize(np.asarray(vecs, dtype=np.float32))
    return E, {"backend": f"openai:{model}", "dim": int(E.shape[1])}


def embed_from_npz(docs: list[DocRecord], npz_path: str) -> tuple[np.ndarray, dict]:
    """Align precomputed embeddings from an .npz snapshot (`paths` + `doc_vecs_f16` or `vectors`)."""
    z = np.load(npz_path, allow_pickle=False)
    raw_paths = [str(p).replace("\\", "/") for p in z["paths"]]
    V_raw = z["doc_vecs_f16"] if "doc_vecs_f16" in z else z["vectors"]
    V_raw = _l2_normalize(V_raw.astype(np.float32))
    by_path = {p: V_raw[i] for i, p in enumerate(raw_paths)}
    dim = V_raw.shape[1]
    out = np.zeros((len(docs), dim), dtype=np.float32)
    matched = 0
    for i, d in enumerate(docs):
        vec = by_path.get(d.path)
        if vec is not None:
            out[i] = vec
            matched += 1
    if matched < len(docs):
        # Fall back to mean vector for any missing docs
        mean_v = out.mean(axis=0)
        for i in range(len(docs)):
            if np.linalg.norm(out[i]) < 1e-8:
                out[i] = mean_v
    return _l2_normalize(out), {"backend": f"npz:{os.path.basename(npz_path)}", "dim": dim, "matched": matched}


def compute_embeddings(
    docs: list[DocRecord],
    backend: str = "tfidf",
    model: str | None = None,
    base_url: str | None = None,
    npz_path: str | None = None,
) -> tuple[np.ndarray, dict]:
    if backend == "tfidf":
        return embed_tfidf_svd(docs)
    if backend == "ollama":
        return embed_ollama(docs, model=model or "nomic-embed-text", base_url=base_url or "http://127.0.0.1:11434")
    if backend == "openai":
        return embed_openai(docs, model=model or "text-embedding-3-small", base_url=base_url or "https://api.openai.com/v1")
    if backend == "npz":
        if not npz_path:
            raise ValueError("--npz-path is required when --embedder npz")
        return embed_from_npz(docs, npz_path)
    raise ValueError(f"Unsupported embedding backend: {backend}")
