"""Pure-NumPy information-theoretic, graph-theoretic & honeycomb self-organization analysis engine.

Implements from first principles (zero heavy ML/graph dependencies):
  1. Dual-Channel Hybrid Graph (explicit links + cosine kNN)
  2. Exact Two-Level Map Equation (Infomap, Rosvall & Bergstrom) + 2D Structural Entropy H^2 (Li & Pan 2016)
  3. Ollivier-Ricci Curvature via log-domain Sinkhorn Optimal Transport (negative = bridges, positive = redundant clusters)
  4. Burt's Structural Holes (Effective Size & Constraint) + Global PageRank
  5. Stream Boilerplate & Roy-Vetterli Effective Rank Redundancy Diagnosis (anisotropy-aware)
  6. Exact Hexagonal Kohonen Self-Organizing Map (Hex-SOM) + U-Matrix + Topographic Error
  7. Camazine Concentric Three-Ring Assignment (Brood / Pollen / Honey) + 5D Stigmergic Pheromones
"""
from __future__ import annotations

import math
import re
import time
from collections import Counter, defaultdict
from typing import Any

import numpy as np

from .scanner import DocRecord, norm_name, strip_parens, tokenize


def plogp(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    m = x > 1e-15
    out = np.zeros_like(x)
    out[m] = x[m] * np.log2(x[m])
    return out


def shannon_entropy_bits(values: list[float] | np.ndarray) -> float:
    p = np.asarray(values, dtype=np.float64)
    s = p.sum()
    if s <= 1e-15:
        return 0.0
    p = p / s
    return float(-np.sum(plogp(p)))


def effective_rank(vecs: np.ndarray) -> float:
    """Roy & Vetterli (2007) Effective Rank = exp(H(normalized eigenvalues of Gram matrix))."""
    if len(vecs) <= 1:
        return float(len(vecs))
    G = (vecs @ vecs.T).astype(np.float64)
    eigvals = np.maximum(np.linalg.eigvalsh(G), 0.0)
    tot = eigvals.sum()
    if tot <= 1e-12:
        return 1.0
    p = eigvals / tot
    p = p[p > 1e-12]
    return float(np.exp(-np.sum(p * np.log(p))))


def map_equation_codelength(W_adj: list[dict[int, float]], labels: list[int]) -> tuple[float, float, float, float]:
    """Exact undirected Map Equation L(M) in bits/step. Returns (L_total, L_index, L_module, L_flat)."""
    deg = np.array([sum(nbrs.values()) for nbrs in W_adj], dtype=np.float64)
    two_m = float(deg.sum())
    if two_m <= 1e-12:
        return 0.0, 0.0, 0.0, 0.0
    p_i = deg / two_m
    L1 = float(-np.sum(plogp(p_i)))

    mod_vol: dict[int, float] = defaultdict(float)
    mod_cut: dict[int, float] = defaultdict(float)
    for u, nbrs in enumerate(W_adj):
        cu = labels[u]
        mod_vol[cu] += deg[u]
        for v, w in nbrs.items():
            if labels[v] != cu:
                mod_cut[cu] += w

    mods = list(mod_vol.keys())
    q_m = np.array([mod_cut[m] / two_m for m in mods], dtype=np.float64)
    p_m = np.array([mod_vol[m] / two_m for m in mods], dtype=np.float64)
    q_sum = float(q_m.sum())
    p_circle = q_m + p_m

    L_index = float(q_sum * np.log2(q_sum) - np.sum(plogp(q_m))) if q_sum > 1e-15 else 0.0
    L_module = float(np.sum(plogp(p_circle)) - np.sum(plogp(q_m)) + L1)
    return L_index + L_module, L_index, L_module, L1


def structural_entropy_2d(W_adj: list[dict[int, float]], labels: list[int]) -> tuple[float, float]:
    """Exact 1D & 2D Structural Entropy (Angsheng Li & Yicheng Pan, IEEE TIT 2016)."""
    deg = np.array([sum(nbrs.values()) for nbrs in W_adj], dtype=np.float64)
    two_m = float(deg.sum())
    if two_m <= 1e-12:
        return 0.0, 0.0
    H1 = float(-np.sum(plogp(deg / two_m)))

    mod_vol: dict[int, float] = defaultdict(float)
    mod_cut: dict[int, float] = defaultdict(float)
    mod_nodes: dict[int, list[int]] = defaultdict(list)
    for u, nbrs in enumerate(W_adj):
        cu = labels[u]
        mod_vol[cu] += deg[u]
        mod_nodes[cu].append(u)
        for v, w in nbrs.items():
            if labels[v] != cu:
                mod_cut[cu] += w

    H2 = 0.0
    for m, members in mod_nodes.items():
        Vm, gm = mod_vol[m], mod_cut[m]
        if Vm <= 1e-15:
            continue
        if gm > 1e-15:
            H2 += -(gm / two_m) * math.log2(Vm / two_m)
        for u in members:
            if deg[u] > 1e-15:
                H2 += -(deg[u] / two_m) * math.log2(deg[u] / Vm)
    return H1, H2


def optimize_infomap(W_adj: list[dict[int, float]], seed: int = 42, max_passes: int = 25):
    """Two-phase exact delta-L Map Equation optimizer (node movement + super-node coarsening)."""
    rng = np.random.default_rng(seed)

    def _plogp_s(x: float) -> float:
        return x * math.log2(x) if x > 1e-15 else 0.0

    def _run_level(adj: list[dict[int, float]]) -> list[int]:
        n = len(adj)
        deg = np.array([sum(nbrs.values()) for nbrs in adj], dtype=np.float64)
        two_m = float(deg.sum())
        if two_m <= 1e-12 or n <= 1:
            return list(range(n))
        labels = list(range(n))
        mod_vol = {i: deg[i] for i in range(n)}
        mod_cut = {i: deg[i] - adj[i].get(i, 0.0) for i in range(n)}
        q_sum_w = sum(mod_cut.values())
        inv_2m = 1.0 / two_m

        def _mod_term(vol_w: float, cut_w: float) -> float:
            qm, pm = cut_w * inv_2m, vol_w * inv_2m
            return -2.0 * _plogp_s(qm) + _plogp_s(qm + pm)

        order = np.arange(n)
        for _ in range(max_passes):
            rng.shuffle(order)
            moved = 0
            for u in order:
                du = deg[u]
                if du <= 1e-15:
                    continue
                cu = labels[u]
                sw = adj[u].get(u, 0.0)
                w_to_mod: dict[int, float] = defaultdict(float)
                for v, w in adj[u].items():
                    if v != u:
                        w_to_mod[labels[v]] += w
                w_in_cu = w_to_mod.get(cu, 0.0)
                vol_cu_old, cut_cu_old = mod_vol[cu], mod_cut[cu]
                vol_cu_new = vol_cu_old - du
                cut_cu_new = max(0.0, cut_cu_old - (du - sw) + 2.0 * w_in_cu)
                dq_rem = cut_cu_new - cut_cu_old

                best_c, best_delta = cu, -1e-11
                t_cu_old = _mod_term(vol_cu_old, cut_cu_old)
                t_cu_new = _mod_term(vol_cu_new, cut_cu_new) if vol_cu_new > 1e-12 else 0.0
                base_q_old = _plogp_s(q_sum_w * inv_2m)

                for cand, w_to_c in w_to_mod.items():
                    if cand == cu:
                        continue
                    vc_old, cc_old = mod_vol[cand], mod_cut[cand]
                    vc_new = vc_old + du
                    cc_new = max(0.0, cc_old + (du - sw) - 2.0 * w_to_c)
                    q_new = max(0.0, q_sum_w + dq_rem + (cc_new - cc_old))
                    delta = (
                        (_plogp_s(q_new * inv_2m) - base_q_old)
                        + (t_cu_new - t_cu_old)
                        + (_mod_term(vc_new, cc_new) - _mod_term(vc_old, cc_old))
                    )
                    if delta < best_delta:
                        best_delta, best_c = delta, cand

                if best_c != cu:
                    w_best = w_to_mod[best_c]
                    vb_old, cb_old = mod_vol[best_c], mod_cut[best_c]
                    vb_new = vb_old + du
                    cb_new = max(0.0, cb_old + (du - sw) - 2.0 * w_best)
                    q_sum_w = max(0.0, q_sum_w + dq_rem + (cb_new - cb_old))
                    mod_vol[cu], mod_cut[cu] = vol_cu_new, cut_cu_new
                    if vol_cu_new <= 1e-12:
                        del mod_vol[cu]
                        del mod_cut[cu]
                    mod_vol[best_c], mod_cut[best_c] = vb_new, cb_new
                    labels[u] = best_c
                    moved += 1
            if moved == 0:
                break

        uniq: dict[int, int] = {}
        return [uniq.setdefault(c, len(uniq)) for c in labels]

    fine = _run_level(W_adj)
    n_fine = len(set(fine))
    s_adj: list[dict[int, float]] = [defaultdict(float) for _ in range(n_fine)]
    for u, nbrs in enumerate(W_adj):
        cu = fine[u]
        for v, w in nbrs.items():
            s_adj[cu][fine[v]] += w
    macro_of_fine = _run_level([dict(d) for d in s_adj])
    macro = [macro_of_fine[c] for c in fine]
    return fine, macro, map_equation_codelength(W_adj, fine), map_equation_codelength(W_adj, macro)


def compute_ollivier_ricci(
    edges_list: list[tuple[int, int, float, str]],
    W_adj: list[dict[int, float]],
    V: np.ndarray,
    alpha: float = 0.5,
    iters: int = 22,
    reg: float = 0.02,
) -> list[float]:
    """Log-domain Sinkhorn Ollivier-Ricci curvature kappa(u, v) = 1 - W_1(mu_u, mu_v) / d(u, v)."""
    out: list[float] = []
    for u, v, _, _ in edges_list:
        d_uv = max(1e-4, float(1.0 - np.dot(V[u], V[v])))
        nu, nv = W_adj[u], W_adj[v]
        if not nu or not nv:
            out.append(0.0)
            continue

        def _support(node: int, nbrs: dict[int, float]) -> tuple[list[int], np.ndarray]:
            items = sorted(nbrs.items(), key=lambda x: -x[1])[:20] if len(nbrs) > 20 else list(nbrs.items())
            s = sum(w for _, w in items) or 1.0
            return [node] + [k for k, _ in items], np.array([alpha] + [(1.0 - alpha) * w / s for _, w in items], dtype=np.float64)

        su, mu = _support(u, nu)
        sv, mv = _support(v, nv)
        C = np.maximum(0.0, 1.0 - (V[su] @ V[sv].T)).astype(np.float64)
        log_mu = np.log(np.maximum(mu, 1e-30))
        log_mv = np.log(np.maximum(mv, 1e-30))
        M = -C / reg
        f = np.zeros(len(mu), dtype=np.float64)
        g = np.zeros(len(mv), dtype=np.float64)
        for _ in range(iters):
            tmp = M + g[None, :]
            mx = np.max(tmp, axis=1)
            f = log_mu - (mx + np.log(np.sum(np.exp(tmp - mx[:, None]), axis=1)))
            tmp2 = M + f[:, None]
            mx2 = np.max(tmp2, axis=0)
            g = log_mv - (mx2 + np.log(np.sum(np.exp(tmp2 - mx2[None, :]), axis=0)))
        P = np.exp(M + f[:, None] + g[None, :])
        W1 = float(np.sum(P * C))
        out.append(max(-1.5, min(1.0, 1.0 - W1 / d_uv)))
    return out


def compute_pagerank(W_adj: list[dict[int, float]], damping: float = 0.85, iters: int = 40) -> np.ndarray:
    n = len(W_adj)
    deg = np.array([sum(nbrs.values()) for nbrs in W_adj], dtype=np.float64)
    pr = np.full(n, 1.0 / max(n, 1), dtype=np.float64)
    for _ in range(iters):
        nxt = np.full(n, (1.0 - damping) / max(n, 1), dtype=np.float64)
        nxt += damping * pr[deg <= 1e-12].sum() / max(n, 1)
        for u, nbrs in enumerate(W_adj):
            if deg[u] > 1e-12:
                coef = damping * pr[u] / deg[u]
                for v, w in nbrs.items():
                    nxt[v] += coef * w
        pr = nxt
    return pr


def compute_burt_holes(W_adj: list[dict[int, float]]) -> tuple[np.ndarray, np.ndarray]:
    """Burt (1992) structural hole constraint & effective size."""
    n = len(W_adj)
    p_maps, m_maps = [], []
    for nbrs in W_adj:
        tot = sum(nbrs.values())
        mx = max(nbrs.values()) if nbrs else 1.0
        p_maps.append({v: w / tot for v, w in nbrs.items()} if tot > 1e-12 else {})
        m_maps.append({v: w / mx for v, w in nbrs.items()} if mx > 1e-12 else {})
    constraint = np.ones(n, dtype=np.float64)
    eff_size = np.zeros(n, dtype=np.float64)
    for i in range(n):
        pi = p_maps[i]
        if not pi:
            continue
        c_sum = es_sum = 0.0
        for j, pij in pi.items():
            ind = red = 0.0
            mj = m_maps[j]
            for q, piq in pi.items():
                if q == j:
                    continue
                pqj = p_maps[q].get(j, 0.0)
                if pqj > 0.0:
                    ind += piq * pqj
                mjq = mj.get(q, 0.0)
                if mjq > 0.0:
                    red += piq * mjq
            c_sum += (pij + ind) ** 2
            es_sum += max(0.0, 1.0 - red)
        constraint[i], eff_size[i] = c_sum, es_sum
    return constraint, eff_size


def choose_som_grid(n_docs: int) -> tuple[int, int]:
    """Pick a clean hexagonal grid size proportional to corpus size.

    The small-vault thresholds are unchanged.  Above 900 notes the grid keeps
    growing with the corpus (target ~6 notes per cell) instead of being capped
    at 14x16; there is no fixed maximum.  Use zoom/pan in the HTML map to
    inspect large grids.
    """
    if n_docs <= 35:
        return 4, 5
    if n_docs <= 120:
        return 5, 7
    if n_docs <= 350:
        return 8, 10
    if n_docs <= 900:
        return 11, 13
    target_cells = math.ceil(n_docs / 6.0)
    cols = math.ceil(math.sqrt(target_cells * 1.25))
    rows = math.ceil(target_cells / cols)
    return rows, cols


def train_hex_som(V: np.ndarray, rows: int, cols: int, epochs: int = 55):
    """Exact batch Kohonen Self-Organizing Map on a pointy-top hexagonal lattice."""
    n, d = V.shape
    M = rows * cols
    hex_rc = np.array([(r, c) for r in range(rows) for c in range(cols)], dtype=np.int32)
    hex_xy = np.zeros((M, 2), dtype=np.float64)
    for idx, (r, c) in enumerate(hex_rc):
        hex_xy[idx, 0] = c + (0.5 if (r % 2 == 1) else 0.0)
        hex_xy[idx, 1] = r * (math.sqrt(3.0) / 2.0)

    diff = hex_xy[:, None, :] - hex_xy[None, :, :]
    D2 = np.sum(diff ** 2, axis=-1)
    hex_neighbors = [np.where((D2[i] > 0.1) & (D2[i] < 1.25))[0].tolist() for i in range(M)]

    V_mean = V.mean(axis=0)
    Vc = V - V_mean
    _, _, Vt = np.linalg.svd(Vc, full_matrices=False)
    pc1 = Vt[0]
    pc2 = Vt[1] if Vt.shape[0] > 1 else Vt[0]
    s1 = float(np.std(Vc @ pc1)) * 1.8 or 0.1
    s2 = float(np.std(Vc @ pc2)) * 1.8 or 0.1

    nx = (hex_xy[:, 0] - hex_xy[:, 0].mean()) / max(float(hex_xy[:, 0].std()), 1e-6)
    ny = (hex_xy[:, 1] - hex_xy[:, 1].mean()) / max(float(hex_xy[:, 1].std()), 1e-6)
    W = V_mean[None, :] + (nx[:, None] * s1 * pc1[None, :]) + (ny[:, None] * s2 * pc2[None, :])
    W = W / np.maximum(np.linalg.norm(W, axis=1, keepdims=True), 1e-12)

    sigma0, sigma_end = max(rows, cols) * 0.42, 0.55
    for ep in range(epochs):
        t = ep / max(epochs - 1, 1)
        sigma = sigma0 * ((sigma_end / sigma0) ** t)
        bmu = np.argmax(V @ W.T, axis=1)
        H_bmu = np.exp(-D2 / (2.0 * sigma * sigma))[bmu]
        num = H_bmu.T @ V
        den = H_bmu.sum(axis=0)[:, None]
        mask = den[:, 0] > 1e-8
        W_new = W.copy()
        W_new[mask] = num[mask] / den[mask]
        W = W_new / np.maximum(np.linalg.norm(W_new, axis=1, keepdims=True), 1e-12)

    sims = V @ W.T
    bmu = np.argmax(sims, axis=1)
    q_err = float(np.mean(1.0 - sims[np.arange(n), bmu]))
    u_mat = np.array(
        [float(np.mean(1.0 - (W[nbrs] @ W[i]))) if nbrs else 0.0 for i, nbrs in enumerate(hex_neighbors)],
        dtype=np.float64,
    )
    k2 = min(2, M)
    top2 = np.argpartition(-sims, k2 - 1, axis=1)[:, :k2]
    topo_err = (
        sum(1 for i in range(n) if int(top2[i, 1]) not in hex_neighbors[int(top2[i, 0])]) / max(n, 1)
        if k2 == 2
        else 0.0
    )
    return bmu, hex_rc, hex_xy, W, u_mat, hex_neighbors, q_err, topo_err


def diagnose_stream_redundancy(docs: list[DocRecord], V: np.ndarray, idxs: list[int]) -> dict[str, Any]:
    """Anisotropy-aware vector + boilerplate-stripped lexical effective rank diagnosis."""
    idxs = sorted(idxs, key=lambda i: docs[i].path)
    n = len(idxs)
    subV = V[idxs]
    subS = subV @ subV.T
    tri = subS[np.triu_indices(n, k=1)] if n > 1 else np.array([1.0])
    mu = V.mean(axis=0)
    Vc = subV - mu
    Vc = Vc / np.maximum(np.linalg.norm(Vc, axis=1, keepdims=True), 1e-12)
    Sc = Vc @ Vc.T
    tri_c = Sc[np.triu_indices(n, k=1)] if n > 1 else np.array([1.0])

    # Boilerplate detection: lines recurring in >= 70% of docs in this folder
    raw_lines = [[ln.strip() for ln in docs[i].text.splitlines() if ln.strip()] for i in idxs]
    lc: Counter[str] = Counter()
    for lines in raw_lines:
        for ln in set(lines):
            lc[ln] += 1
    thresh = max(2, int(0.7 * n))
    boiler = {ln for ln, c in lc.items() if c >= thresh}
    tot_lines = sum(len(l) for l in raw_lines)
    boiler_lines = sum(sum(1 for ln in l if ln in boiler) for l in raw_lines)

    doc_toks = [tokenize("\n".join(ln for ln in l if ln not in boiler)) for l in raw_lines]
    df: Counter[str] = Counter()
    for toks in doc_toks:
        df.update(set(toks))
    vocab = {t: k for k, t in enumerate(sorted(df))}
    M = np.zeros((n, max(len(vocab), 1)), dtype=np.float64)
    if vocab:
        for r, toks in enumerate(doc_toks):
            tf = Counter(toks)
            for t, c in tf.items():
                M[r, vocab[t]] = (1.0 + math.log(c)) * math.log((n + 1.0) / (df[t] + 0.5))
    Mn = M / np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-12)
    lex_erank = effective_rank(Mn) if n > 1 else float(n)

    seen: set[str] = set()
    new_rates: list[float] = []
    for r, toks in enumerate(doc_toks):
        if r > 0 and toks:
            new_rates.append(sum(1 for t in toks if t not in seen) / len(toks))
        seen.update(toks)

    return {
        "doc_count": n,
        "boilerplate_line_ratio": round(boiler_lines / max(tot_lines, 1), 4),
        "vector_mean_sim": round(float(np.mean(tri)), 4),
        "vector_centered_sim": round(float(np.mean(tri_c)), 4),
        "lexical_effective_rank": round(lex_erank, 2),
        "content_redundancy": round(1.0 - lex_erank / max(n, 1), 4),
        "marginal_new_token_rate": round(float(np.mean(new_rates)), 4) if new_rates else 1.0,
    }


def realm_label_info(docs, folder_names: list[str], members: list[int]) -> dict[str, Any]:
    """Name a realm by its dominant 领域/学科, not by doc-type folders.

    Infomap still does the partitioning; document metadata only supplies a
    readable label.  Fields with less than 65% coverage fall back to the old
    folder-leaf naming, so vaults without metadata keep working.
    """
    size = len(members)
    fc = Counter(folder_names[i] for i in members)
    discs = Counter((docs[i].discipline or "").strip() for i in members if (docs[i].discipline or "").strip())
    domains = Counter((docs[i].domain or "").strip() for i in members if (docs[i].domain or "").strip())
    meta_cov = sum(1 for i in members if (docs[i].discipline or "").strip() or (docs[i].domain or "").strip())

    if meta_cov >= 0.65 * size and domains:
        top = domains.most_common(2)
        if len(top) == 1 or top[0][1] >= 0.65 * size or top[1][1] < 0.15 * size:
            label = top[0][0]
        else:
            label = " · ".join(k for k, _ in top)
        source = "domain"
    elif meta_cov >= 0.65 * size and discs:
        top = discs.most_common(2)
        if len(top) == 1 or top[0][1] >= 0.65 * size or top[1][1] < 0.15 * size:
            label = top[0][0].split("/", 1)[1] if "/" in top[0][0] else top[0][0]
        else:
            label = " · ".join((k.split("/", 1)[1] if "/" in k else k) for k, _ in top)
        source = "discipline"
    else:
        top_fs = [k.split("/")[-1] for k, _ in fc.most_common(2)]
        label = (top_fs[0] if (len(top_fs) == 1 or fc.most_common(1)[0][1] >= 0.65 * size)
                 else " · ".join(top_fs))
        source = "folder"
    return {
        "label": label.replace("/", " · ")[:32],
        "label_source": source,
        "top_folders": fc.most_common(4),
        "top_disciplines": discs.most_common(4),
        "top_domains": domains.most_common(4),
    }


def analyze_vault(
    docs: list[DocRecord],
    V: np.ndarray,
    embed_meta: dict[str, Any],
    knn_k: int = 8,
    sim_threshold: float = 0.55,
) -> dict[str, Any]:
    """Run the full Stage-1 mathematical pipeline and return structured analysis + honeycomb map payload."""
    t0 = time.time()
    N = len(docs)
    if N == 0:
        raise ValueError("Cannot analyze an empty vault (0 Markdown files found)")

    S = (V @ V.T).astype(np.float32)
    np.fill_diagonal(S, -1.0)

    # Explicit link resolution index
    name_to_idx: dict[str, int] = {}
    path_to_idx: dict[str, int] = {d.path: i for i, d in enumerate(docs)}
    for i, d in enumerate(docs):
        for cand in [d.title, d.stem, strip_parens(d.title)] + d.aliases:
            k = norm_name(cand)
            if k and k not in name_to_idx:
                name_to_idx[k] = i

    explicit_edges: dict[tuple[int, int], dict[str, Any]] = {}
    exp_out: dict[int, set[int]] = defaultdict(set)
    exp_in: dict[int, set[int]] = defaultdict(set)
    dangling: Counter[str] = Counter()
    resolved_cnt = unresolved_cnt = 0

    for i, d in enumerate(docs):
        for lk in d.links:
            tgt = lk["target"]
            j = path_to_idx.get(tgt) if tgt in path_to_idx else name_to_idx.get(norm_name(tgt))
            if j is not None and j != i:
                resolved_cnt += 1
                exp_out[i].add(j)
                exp_in[j].add(i)
                a, b = (i, j) if i < j else (j, i)
                if (a, b) not in explicit_edges:
                    explicit_edges[(a, b)] = {"sim": float(S[a, b]), "dir_cnt": 1, "desc": lk.get("desc", "")}
                else:
                    explicit_edges[(a, b)]["dir_cnt"] += 1
            elif j != i:
                unresolved_cnt += 1
                dangling[tgt] += 1

    # Semantic kNN edges (adaptive floor when TF-IDF cosines are naturally lower than dense models)
    k_eff = min(knn_k, max(1, N - 1))
    eff_thresh = sim_threshold if "tfidf" not in str(embed_meta.get("backend", "")) else min(sim_threshold, 0.28)
    semantic_edges: dict[tuple[int, int], float] = {}
    top_sim = np.zeros(N, dtype=np.float32)
    mean_top5 = np.zeros(N, dtype=np.float32)
    nearest_id = np.zeros(N, dtype=np.int32)

    for i in range(N):
        row = S[i]
        idx_k = np.argpartition(-row, k_eff - 1)[:k_eff]
        idx_k = idx_k[np.argsort(-row[idx_k])]
        nearest_id[i] = int(idx_k[0])
        top_sim[i] = float(row[idx_k[0]])
        mean_top5[i] = float(np.mean(row[idx_k[: min(5, k_eff)]]))
        for j in idx_k:
            sim = float(row[j])
            if sim >= eff_thresh:
                a, b = (i, int(j)) if i < int(j) else (int(j), i)
                semantic_edges[(a, b)] = sim

    # Dual-Channel Hybrid Graph
    W_adj_dd: list[dict[int, float]] = [defaultdict(float) for _ in range(N)]
    all_edges_meta: list[tuple[int, int, float, str]] = []
    for u, v in sorted(set(explicit_edges) | set(semantic_edges)):
        in_e = (u, v) in explicit_edges
        in_s = (u, v) in semantic_edges
        sim = float(S[u, v])
        w = (1.0 + 0.3 * (explicit_edges[(u, v)]["dir_cnt"] - 1) if in_e else 0.0) + (
            0.85 * max(0.05, sim) if in_s else 0.0
        )
        etype = "both" if (in_e and in_s) else ("explicit" if in_e else "semantic")
        W_adj_dd[u][v] = w
        W_adj_dd[v][u] = w
        all_edges_meta.append((u, v, w, etype))
    W_adj = [dict(d) for d in W_adj_dd]

    # Map Equation & Structural Entropy: folders vs Infomap
    folder_names = [d.folder for d in docs]
    f_map = {name: i for i, name in enumerate(sorted(set(folder_names)))}
    folder_labels = [f_map[f] for f in folder_names]
    L_cur = map_equation_codelength(W_adj, folder_labels)
    H1, H2_cur = structural_entropy_2d(W_adj, folder_labels)

    best_im = None
    for sd in (42, 137, 2026):
        fl, ml, Lf, Lm = optimize_infomap(W_adj, seed=sd)
        if best_im is None or Lf[0] < best_im[2][0]:
            best_im = (fl, ml, Lf, Lm)
    fine_labels, macro_labels, L_fine, L_macro = best_im
    _, H2_fine = structural_entropy_2d(W_adj, fine_labels)
    _, H2_macro = structural_entropy_2d(W_adj, macro_labels)

    # PageRank, Burt Structural Holes & Ollivier-Ricci Curvature
    pr = compute_pagerank(W_adj)
    constraint, eff_size = compute_burt_holes(W_adj)
    kappas = compute_ollivier_ricci(all_edges_meta, W_adj, V)
    node_k_sum = np.zeros(N, dtype=np.float64)
    node_k_cnt = np.zeros(N, dtype=np.int32)
    for (u, v, _, _), kap in zip(all_edges_meta, kappas):
        node_k_sum[u] += kap
        node_k_cnt[u] += 1
        node_k_sum[v] += kap
        node_k_cnt[v] += 1
    node_kappa = np.where(node_k_cnt > 0, node_k_sum / np.maximum(node_k_cnt, 1), 0.0)
    k_arr = np.asarray(kappas, dtype=np.float64) if kappas else np.zeros(1)

    # Hex-SOM
    rows, cols = choose_som_grid(N)
    bmu, hex_rc, hex_xy, W_som, u_mat, hex_nbrs, q_err, topo_err = train_hex_som(V, rows=rows, cols=cols)

    # Camazine 3-Ring classification
    pr_p90 = float(np.percentile(pr, 90)) if N > 5 else 0.0
    es_p90 = float(np.percentile(eff_size, 90)) if N > 5 else 0.0
    rings: list[str] = []
    for i, d in enumerate(docs):
        if d.ring_hint in ("brood", "pollen", "honey", "honey_distill"):
            rings.append(d.ring_hint)
        elif pr[i] >= pr_p90 or (eff_size[i] >= es_p90 and constraint[i] < 0.30):
            rings.append("pollen")
        else:
            rings.append("honey")

    # Macro realm labels & fine communities
    macro_members: dict[int, list[int]] = defaultdict(list)
    for i, m in enumerate(macro_labels):
        macro_members[m].append(i)

    macro_realms = []
    for m, members in sorted(macro_members.items(), key=lambda x: -len(x[1])):
        hub_i = max(members, key=lambda i: pr[i])
        info = realm_label_info(docs, folder_names, members)
        macro_realms.append({
            "macro_id": int(m),
            "size": len(members),
            "label": info["label"],
            "label_source": info["label_source"],
            "hub_title": docs[hub_i].title,
            "sub_comms": len({fine_labels[i] for i in members}),
            "top_folders": info["top_folders"],
            "top_disciplines": info["top_disciplines"],
            "top_domains": info["top_domains"],
        })

    # Different structural realms can share a dominant field; disambiguate the
    # legend with a representative hub (then discipline root, then realm id).
    label_counts = Counter(r["label"] for r in macro_realms)
    used_labels: set[str] = set()
    for r in macro_realms:
        base = r["label"]
        if label_counts[base] > 1:
            suffixes: list[str] = []
            hub = r["hub_title"].strip()
            if hub and hub != base:
                suffixes.append(hub)
            roots = Counter(
                docs[i].discipline.split("/", 1)[0].strip()
                for i in macro_members[r["macro_id"]]
                if (docs[i].discipline or "").strip()
            )
            if roots:
                root = roots.most_common(1)[0][0]
                if root and root != base and root not in hub:
                    suffixes.append(root)
            for suffix in suffixes:
                candidate = f"{base} · {suffix}"[:40]
                if candidate not in used_labels and candidate not in label_counts:
                    r["label"] = candidate
                    break
            else:
                r["label"] = f"{base} #{r['macro_id']}"
        used_labels.add(r["label"])

    # Misplaced documents (folder disagrees with majority of fine community)
    comm_members: dict[int, list[int]] = defaultdict(list)
    for i, c in enumerate(fine_labels):
        comm_members[c].append(i)
    misplaced = []
    for i in range(N):
        members = comm_members[fine_labels[i]]
        if len(members) < 4:
            continue
        fc = Counter(folder_names[x] for x in members)
        dom_f, dom_n = fc.most_common(1)[0]
        if folder_names[i] != dom_f and dom_n / len(members) >= 0.55:
            misplaced.append({
                "id": i, "title": docs[i].title, "path": docs[i].path,
                "current_folder": folder_names[i], "flow_folder": dom_f,
                "purity": round(dom_n / len(members), 3),
            })

    # Cross-folder hidden bridges (semantic-only, high sim, different folders)
    hidden_bridges = []
    for (u, v, _, etype), kap in zip(all_edges_meta, kappas):
        if etype == "semantic" and folder_names[u] != folder_names[v]:
            sim = float(S[u, v])
            if sim >= max(eff_thresh + 0.08, 0.36):
                hidden_bridges.append({
                    "u": u, "v": v, "u_title": docs[u].title, "v_title": docs[v].title,
                    "u_path": docs[u].path, "v_path": docs[v].path,
                    "u_folder": folder_names[u], "v_folder": folder_names[v],
                    "sim": round(sim, 4), "kappa": round(float(kap), 4),
                })
    hidden_bridges.sort(key=lambda x: (-x["sim"], x["kappa"]))

    # Stream redundancy diagnosis for folders with >= 4 docs
    by_folder: dict[str, list[int]] = defaultdict(list)
    for i, f in enumerate(folder_names):
        by_folder[f].append(i)
    stream_diag = []
    for f, idxs in sorted(by_folder.items(), key=lambda x: -len(x[1])):
        if len(idxs) >= 4:
            sd = diagnose_stream_redundancy(docs, V, idxs)
            sd["folder"] = f
            stream_diag.append(sd)

    # Structural hole brokers
    brokers = []
    for i in range(N):
        if len(W_adj[i]) >= 3:
            brokers.append({
                "id": i, "title": docs[i].title, "path": docs[i].path, "folder": folder_names[i],
                "eff_size": round(float(eff_size[i]), 2), "constraint": round(float(constraint[i]), 4),
                "pagerank": round(float(pr[i] * N), 3), "exp_deg": len(exp_out[i] | exp_in[i]),
                "score": round(float(eff_size[i] / (constraint[i] + 0.05)), 2),
            })
    brokers.sort(key=lambda x: -x["score"])

    # Node records with 5D Stigmergic Pheromone Signals
    max_pr = float(pr.max()) or 1.0
    nodes = []
    for i, d in enumerate(docs):
        ring = rings[i]
        en = (0.85 if ring == "brood" else 0.50 if ring == "pollen" else 0.14 if ring == "honey_distill" else 0.22) + 0.15 * float(pr[i] / max_pr)
        ig = round(float(max(0.0, 1.0 - mean_top5[i])), 4)
        unres = sum(1 for lk in d.links if lk["target"] not in path_to_idx and norm_name(lk["target"]) not in name_to_idx)
        ten = round(min(1.0, unres * 0.25 + (0.30 if (ring == "brood" and not d.links) else 0.0)), 4)
        nodes.append({
            "id": i, "path": d.path, "title": d.title, "aliases": d.aliases,
            "category": d.category, "folder": d.folder, "doc_type": d.doc_type,
            "discipline": getattr(d, "discipline", ""), "domain": getattr(d, "domain", ""),
            "created": d.created, "chars": d.chars, "chunks": len(d.chunks),
            "summary": d.summary, "fine_comm": int(fine_labels[i]), "macro_comm": int(macro_labels[i]),
            "hex_cell": int(bmu[i]), "hex_r": int(hex_rc[bmu[i], 0]), "hex_c": int(hex_rc[bmu[i], 1]),
            "pagerank": round(float(pr[i] * N), 4), "eff_size": round(float(eff_size[i]), 2),
            "constraint": round(float(constraint[i]), 4), "exp_deg": len(exp_out[i] | exp_in[i]),
            "hyb_deg": len(W_adj[i]), "top_sim": round(float(top_sim[i]), 4),
            "ring": ring, "energy": round(min(1.0, en), 4), "info_gain": ig,
            "tension": ten, "curvature": round(float(node_kappa[i]), 4),
        })

    # Hexagonal cell aggregates
    cell_docs: dict[int, list[int]] = defaultdict(list)
    for i, c_idx in enumerate(bmu):
        cell_docs[int(c_idx)].append(i)
    hex_cells = []
    for cid in range(rows * cols):
        members = cell_docs.get(cid, [])
        r, c = int(hex_rc[cid, 0]), int(hex_rc[cid, 1])
        if members:
            fc = Counter(folder_names[i] for i in members)
            rc = Counter(rings[i] for i in members)
            mc = Counter(int(macro_labels[i]) for i in members)
            hub_i = max(members, key=lambda i: pr[i])
            dom_f = fc.most_common(1)[0][0]
            short_lbl = docs[hub_i].title[:12]
            hex_cells.append({
                "cell_id": cid, "r": r, "c": c, "count": len(members), "doc_ids": members,
                "u_val": round(float(u_mat[cid]), 4), "dominant_folder": dom_f,
                "short_label": short_lbl, "dominant_macro": mc.most_common(1)[0][0],
                "dominant_ring": rc.most_common(1)[0][0], "ring_breakdown": dict(rc),
                "hub_title": docs[hub_i].title,
                "mean_info_gain": round(float(np.mean([nodes[i]["info_gain"] for i in members])), 4),
                "mean_curvature": round(float(np.mean([node_kappa[i] for i in members])), 4),
                "mean_tension": round(float(np.mean([nodes[i]["tension"] for i in members])), 4),
                "neighbors": hex_nbrs[cid],
            })
        else:
            hex_cells.append({
                "cell_id": cid, "r": r, "c": c, "count": 0, "doc_ids": [],
                "u_val": round(float(u_mat[cid]), 4), "dominant_folder": "Empty transition cell",
                "short_label": "", "dominant_macro": -1, "dominant_ring": "empty", "ring_breakdown": {},
                "hub_title": "", "mean_info_gain": 0.0, "mean_curvature": 0.0, "mean_tension": 0.0,
                "neighbors": hex_nbrs[cid],
            })

    # Map bridge overlay (between distinct hex cells)
    cbridge: dict[tuple[int, int], dict[str, Any]] = {}
    for b in hidden_bridges[:60]:
        ca, cb = int(bmu[b["u"]]), int(bmu[b["v"]])
        if ca == cb:
            continue
        key = (min(ca, cb), max(ca, cb))
        if key not in cbridge or b["sim"] > cbridge[key]["max_sim"]:
            is_core = rings[b["u"]] == "brood" or rings[b["v"]] == "brood"
            cbridge[key] = {
                "a": key[0], "b": key[1], "max_sim": b["sim"], "min_kappa": b["kappa"],
                "is_core": is_core, "sample": f"{b['u_title']} ↔ {b['v_title']}",
            }
    map_bridges = sorted(cbridge.values(), key=lambda x: (not x["is_core"], -x["max_sim"]))[:50]

    # Explicit + hypothesis edges export for graph builder
    explicit_list = [
        {"u_path": docs[u].path, "v_path": docs[v].path, "desc": info["desc"], "sim": round(info["sim"], 4)}
        for (u, v), info in explicit_edges.items()
    ]

    l1 = L_cur[3] or 1.0
    return {
        "meta": {
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "elapsed_sec": round(time.time() - t0, 2),
            "embedder": embed_meta,
            "rows": rows, "cols": cols,
            "total_docs": N,
            "total_chunks": sum(len(d.chunks) for d in docs),
            "rings": dict(Counter(rings)),
            "categories": dict(Counter(d.category for d in docs)),
        },
        "graph": {
            "explicit_edges": len(explicit_edges),
            "resolved_links": resolved_cnt,
            "unresolved_links": unresolved_cnt,
            "resolution_rate": round(resolved_cnt / max(resolved_cnt + unresolved_cnt, 1), 4),
            "semantic_edges": len(semantic_edges),
            "hybrid_edges": len(all_edges_meta),
            "overlap_both": sum(1 for e in all_edges_meta if e[3] == "both"),
        },
        "information_theory": {
            "L1_flat_bits": round(L_cur[3], 4),
            "H1_bits": round(H1, 4),
            "folder_count": len(f_map),
            "L_folder_bits": round(L_cur[0], 4),
            "L_folder_savings_pct": round((1.0 - L_cur[0] / l1) * 100, 2),
            "H2_folder_bits": round(H2_cur, 4),
            "infomap_fine_count": len(set(fine_labels)),
            "L_fine_bits": round(L_fine[0], 4),
            "L_fine_savings_pct": round((1.0 - L_fine[0] / l1) * 100, 2),
            "H2_fine_bits": round(H2_fine, 4),
            "infomap_macro_count": len(set(macro_labels)),
            "L_macro_bits": round(L_macro[0], 4),
            "L_macro_savings_pct": round((1.0 - L_macro[0] / l1) * 100, 2),
            "H2_macro_bits": round(H2_macro, 4),
        },
        "geometry": {
            "orc_min": round(float(k_arr.min()), 4),
            "orc_median": round(float(np.median(k_arr)), 4),
            "orc_max": round(float(k_arr.max()), 4),
            "negative_bridges": int((k_arr < -0.10).sum()),
            "positive_redundant": int((k_arr > 0.35).sum()),
            "som_grid": f"{rows}x{cols}",
            "som_active_cells": sum(1 for hc in hex_cells if hc["count"] > 0),
            "som_quantization_error": round(q_err, 4),
            "som_topographic_error": round(topo_err, 4),
        },
        "macro_realms": macro_realms,
        "dangling_holes": [{"concept": k, "refs": v} for k, v in dangling.most_common(30)],
        "hidden_bridges": hidden_bridges[:60],
        "misplaced": misplaced[:40],
        "brokers": brokers[:20],
        "stream_diagnosis": stream_diag,
        "hex_cells": hex_cells,
        "map_bridges": map_bridges,
        "nodes": nodes,
        "explicit_edge_pairs": explicit_list,
    }
