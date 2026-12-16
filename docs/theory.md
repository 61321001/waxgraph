**English** · [简体中文](theory.zh-CN.md)

# From Beeswax to Pheromones: The Theory Behind WaxGraph

> This is the *why*, not the *how*. If you just want to run it, read the [README](../README.md). If you want to judge whether the mathematics holds up and where I compromised, read on.

> **No maths? Start with this plain-language overview**
>
> - **What WaxGraph does:** think of your Markdown notes as places in a city. Links and similar content are roads. WaxGraph wants a map that shows which places belong together, where bridges should be built, and which seldom-used paths should quietly fade.
> - **How it judges a grouping:** imagine telling a friend how you walk from note to note. If one grouping lets you describe that walk in fewer words, it is better. That length is called the **description length**, and **the map equation (Infomap)** computes it.
> - **Where are the bridges and the repetition?** If moving from one topic to another takes a long detour, they are connected by a rare bridge. If several notes huddle together with very similar content, that is repetition. This “how far apart” value is **link tightness (curvature)**.
> - **Does a note add something new?** Look at how different it is from the rest and how much independent information a folder holds. Repeated template text does not count. This is measured by **effective rank**.
> - **Why hexagons?** Similar notes go into neighbouring cells, like similar books on a shelf. Where two sides differ sharply, the border is drawn thicker so you can see the boundary.
> - **Why automatic tidying?** A store that only grows becomes noisy. WaxGraph lets unconfirmed links fade and keeps links people confirm — like sorting the day's memories during sleep.
>
> The rest of this article keeps the formulas and the original terms. The table below is your translation key.
>
> | Term | Plain meaning |
> |---|---|
> | Random walk | Imagine starting at one note and clicking to the next at random; WaxGraph uses this to estimate how complicated a route through the notes is |
> | Map equation / Infomap | A way to score a grouping: if it takes fewer bits on average to describe that random walk, the grouping fits the content better |
> | Description length L | That “average number of bits needed to say where you go next”; shorter is better |
> | Two-dimensional structural entropy H² | A score for how clear a two-level grouping is; not the same as description length |
> | Ollivier-Ricci curvature κ | An approximate measure of link tightness: negative usually means a bridge across topics; positive means repeated content packed together |
> | Effective rank | How much independent information a set holds; it drops when lots of content repeats |
> | Hex SOM / U-matrix | A way to lay notes on a hex grid so similar ones sit together; thick lines mark strong differences between neighbouring cells |
> | PageRank | A way to rank notes by how many good links lead to them; WaxGraph starts it from your search terms |
> | Edge bloat | Links pile up, many are unreliable, and search results get buried in noise |
> | Validation gate / Hebbian learning | Guessed links start as “needs confirmation”. Only after different people confirm does a link get stronger — like “links used together get stronger”, but with a threshold |

---

## 0. Three Ways a Knowledge Base Rots

Personal knowledge bases do not die of "not storing enough". They die of three chronic diseases. None of them hurt, which is why nobody treats them.

**One: the ungardened wiki.** Each note looks fine on its own, yet nobody — including you — can answer "what is actually in my vault?". You open the folder tree and see **the intent you had when you created those folders**, not **the path you take when you look something up today**. The gap between intent and path grows monotonically, because folders can only be added, never removed, while your attention keeps moving.

**Two: edge bloat.** The moment a system starts connecting things automatically, the edge count only goes up. An edge that says "these two notes are semantically similar" may be falsified tomorrow, but it stays in the graph, keeps participating in retrieval, keeps influencing ranking. Three months later your graph is a ball of yarn, and every multi-hop query loops back on itself.

**Three: stale-fact contamination.** This is the most insidious one. You wrote "free tier: 100 requests per minute". Three months later you changed it to 60. Both documents are still in the vault, both are embedded, and when someone asks about the free tier they score almost identically. The model receives two contradictory pieces of evidence and either picks one at random or invents a compromise. **The more faithful a knowledge base is to history, the more easily it lies about the present.**

WaxGraph currently targets the first two diseases; the third (stale-fact contamination) is out of scope — you still have to keep old and new conclusions apart in your own notes. And the methodology does not come from software engineering. It comes from **honeybees**.

---

## 1. Four Rules From the Hive

The honeycomb is one of nature's most famous self-organizing artifacts, and it happens to exhibit four properties that map one-to-one onto those four diseases.

### Rule one: there is no blueprint

No architect, no master plan, no single bee that knows how large the comb will become. Each bee decides whether to add wax, and how thick, based on **the local geometry at its own position**. The global hexagonal array is an *emergent* result of local rules, not a designed one.

> Camazine, S. (1991). *Self-organizing pattern formation on the combs of honey bee colonies.* Behavioral Ecology and Sociobiology, 28(1), 61–76.

Implication: **do not try to design a perfect taxonomy.** Any human-authored directory structure is guaranteed to be obsolete within six months. Let structure grow from local relations, and then treat what grew as a **map, not as law**.

### Rule two: the least wax for the most volume

The hexagon is not an aesthetic choice. Among all ways to partition a plane into equal-area cells, the hexagonal tiling minimizes total perimeter — the **honeycomb conjecture**, proved by Thomas Hales in 2001.

> Hales, T. C. (2001). *The honeycomb conjecture.* Discrete & Computational Geometry, 25(1), 1–22.

In information-theoretic language: **the shortest description that covers the most content.** That is precisely what Rissanen's Minimum Description Length principle and Shannon's source coding theorem formalize.

> Rissanen, J. (1978). *Modeling by shortest data description.* Automatica, 14(5), 465–471.
> Shannon, C. E. (1948). *A mathematical theory of communication.* Bell System Technical Journal, 27, 379–423.

### Rule three: leave information in a shared medium (stigmergy)

Bees do not shout at each other. They deposit pheromones on the **shared wax**, and other bees read those traces in passing and add their own. This indirect coordination mechanism is called **stigmergy**, introduced by Pierre-Paul Grassé while studying termites.

> Grassé, P.-P. (1959). *La reconstruction du nid et les coordinations interindividuelles chez Bellicositermes natalensis et Cubitermes sp.* Insectes Sociaux, 6, 41–80.

Implication: **agents should not synchronize state by talking to each other; they should write traces into a shared, readable medium.** This is why every piece of WaxGraph state lives in a single SQLite file rather than being scattered across agent contexts.

### Rule four: three concentric rings

Camazine observed something stronger: on a comb, **brood, pollen, and honey** self-organize into concentric rings. No bee knows that "the centre is the brood chamber". The macro pattern comes purely from local rules — the centre holds a stable temperature suitable for brood, so the queen lays there; pollen is consumed quickly, so it sits one ring out; honey is stored long-term, so it goes on the outside.

Implication: **active things in the centre, stable things on the rim — this is a joint conclusion of thermodynamics and information flow, not an arrangement you get to choose for aesthetic reasons.** Your working notes belong in brood, your encyclopedic entries in honey, your chronological logs on the rim waiting to be distilled.

---

## 2. Turning "Is My Structure Any Good?" Into a Number

With those four rules in hand, the first engineering question appears: **how do you know whether your structure is good?**

"It feels tidy" is not an answer. We need a computable number.

### Random walks and the map equation

Rosvall and Bergstrom produced a beautiful construction in 2008:

> Rosvall, M., & Bergstrom, C. T. (2008). *Maps of random walks on complex networks reveal community structure.* PNAS, 105(4), 1118–1123.

Imagine a reader **random-walking** through your vault: start at one note, follow a link or similarity edge to the next, with transition probability proportional to edge weight. A *good* knowledge base should make that walk **easy to describe** — that is, if you had to explain to a friend how you navigate this vault, a short explanation should cover a long path.

Formally, partition $n$ notes into $m$ modules. Let $p_i$ be the fraction of total node degree in module $i$, and $q_i$ the fraction of edge weight leaving module $i$. The expected two-level description length, in bits per step, is

$$
L(M) = qH(\mathcal{Q}) + \sum_{i=1}^{m} p_i H(\mathcal{P}_i)
$$

where $q = \sum_i q_i$, $H(\mathcal{Q})$ is the entropy of "which module am I entering", and $H(\mathcal{P}_i)$ is the entropy of "walking inside module $i$". The first term is the **cost of the index page**, the second is the **cost of the individual volumes**. It is the classic index-versus-volume trade-off: split more finely and the index grows while each volume shrinks.

$L$ is measured in **bits per step**, with a very concrete meaning: **to walk from any note to any other note, how many bits of direction do you need on average?** The smaller this is, the better your vault navigates.

### Folder tree versus information flow

Here is the most important comparison in this document.

Your folder tree **is also a partition**, so it also has an $L$. The difference is that folders are a partition of **author intent**, while Infomap optimizes a partition of **reader paths**.

Measured on the demo vault (120 notes: 85 foundation entries across five subjects, 10 project notes, 12 weekly logs and 13 idea notes):

| Partition | Groups | $L$ (bits/step) | Saving vs. flat | 2D structural entropy $H^2$ |
|---|---:|---:|---:|---:|
| Flat (one giant volume) | 1 | 6.6732 | — | 6.6732 (i.e. $H^1$) |
| Existing folder tree | 8 | 6.1392 | 8.0% | 5.0081 |
| Infomap fine communities | 19 | 5.9282 | 11.2% | 4.6568 |
| **Infomap macro realms** | **9** | **5.7472** | **13.9%** | **4.7934** |

An early private corpus of roughly 1,600 notes showed a wider gap (folder tree 24.2% vs Infomap 31.9%). **That corpus is not included in this repository and the number cannot be independently reproduced — treat it as an unverified private observation, not a public benchmark.** The only public number here is the 120-note demo above; a reproducible public ground-truth benchmark is still pending.

Note one detail in that table: the fine partition (19 groups) is **worse** than the macro one (9 groups), 5.9282 versus 5.7472. That is not a bug; it is the essence of the map equation. Over-fine partitions let the index layer eat the gains from smaller modules. **Finer is not better — that is a direct corollary of MDL.**

### Two-dimensional structural entropy

The map equation measures navigation cost. A complementary view measures structural uncertainty:

> Li, A., & Pan, Y. (2016). *Structural information and dynamical complexity of networks.* IEEE Transactions on Information Theory, 62(6), 3290–3339.

1D structural entropy $H^1$ is just the entropy of the degree distribution. 2D structural entropy $H^2$, given a partition, sums the uncertainty of "choosing a module" and "choosing a node inside it". It correlates with $L$ but is not the same: $L$ cares about **encoding a walk**, $H^2$ about **the shape of the distribution**. WaxGraph computes both because they point at different failures — a worse $L$ means navigation detoured, a worse $H^2$ means the structure flattened and modules lost distinctiveness.

### One implementation trade-off

Canonical Infomap is **nested** (modules within modules, arbitrary depth). WaxGraph implements **two-level exact optimization**: node moves plus super-node coarsening, greedy on the analytic $\Delta L$, best of several random seeds.

Why not nested? Because **at personal-knowledge-base scale the nested gain is nearly zero while the complexity is quadratic.** Real vaults rarely have more than three meaningful levels. This is a deliberate simplification, and I am writing it here rather than hiding it.

---

## 3. Curvature: Where the Bridges Are, Where the Redundancy Is

The map equation tells you how many pieces there should be. It does not tell you which edge is a genuine cross-domain bridge and which is homogeneous filler.

For that you need **curvature**.

### Ollivier-Ricci curvature

Ollivier defined Ricci curvature for discrete spaces in 2009:

> Ollivier, Y. (2009). *Ricci curvature of Markov chains on metric spaces.* Journal of Functional Analysis, 256(3), 810–864.

The intuition: place a "probability blob" (the one-step random walk distribution) on each of two adjacent nodes, then use **optimal transport** to move one blob onto the other, recording the average transport distance $W_1$. If that distance is **less than** the distance between the nodes themselves, the two neighbourhoods overlap heavily and flow in the same direction — that is **positive curvature**, i.e. redundancy. If transport costs **more** than the node distance, the neighbourhoods are nearly disjoint and the edge is a **bridge** — negative curvature.

$$
\kappa(u,v) = 1 - \frac{W_1(\mu_u, \mu_v)}{d(u,v)}
$$

- $\kappa > 0$: overlapping neighbourhoods, **redundant**.
- $\kappa \approx 0$: flat, ordinary connection.
- $\kappa < 0$: separated neighbourhoods, **cross-domain bridge**.

The value of this quantity is that it turns "are these two notes saying the same thing" from a fuzzy judgement into a **signed number**. The more positive-curvature edges pile up, the more your vault repeats itself; the more negative-curvature edges, the more genuine interdisciplinary tension it holds.

### A deviation I have to admit

**Textbook Ollivier-Ricci curvature uses hop distance on the graph as the metric $d$. WaxGraph uses semantic distance $d(u,v) = 1 - \cos(\mathbf{v}_u, \mathbf{v}_v)$.**

That is not a typo, it is a deliberate choice:

With hop distance, curvature measures **topological redundancy** — whether two notes have the same neighbours. But the redundancy that actually hurts a knowledge base is **semantic**: two notes may have completely different neighbours (one links to ten concepts, the other to eight case studies) while saying the same thing. Hop distance cannot see that; a semantic metric can.

The cost: the resulting $\kappa$ **cannot be compared with published ORC values**. It measures semantic detour cost. I consistently write "semantic curvature" rather than "Ricci curvature" in the docs precisely so as not to impersonate the literature.

### The numerical stability trap

Optimal transport is normally solved as a linear program, or with Sinkhorn iteration plus entropy regularization:

> Cuturi, M. (2013). *Sinkhorn distances: Lightspeed computation of optimal transport.* NeurIPS.

A naive Sinkhorn implementation **always** underflows at low temperature (small $\varepsilon$): the transport matrix is full of $e^{-C/\varepsilon}$, the exponent blows up, and you get 0/0. WaxGraph runs the whole iteration **in log domain**:

```
f = log_mu - logsumexp(M + g, axis=1)
g = log_mv - logsumexp(M + f, axis=0)
```

Each round uses `logsumexp` (subtract the row/column maximum, then add it back), so it can never overflow. The price is writing your own `logsumexp`; the payoff is **stability at any $\varepsilon$**, and pure NumPy finishing a few thousand edges in a few hundred milliseconds.

Measured on the demo vault (245 hybrid edges): median $\kappa \approx 0$, 2 negative-curvature bridges ($\kappa < -0.10$), 29 positive-curvature redundant edges ($\kappa > 0.35$). The ratio is itself informative: **in a healthy vault most edges are flat, redundancy outnumbers bridges, but bridges are what determine structure.**

---

## 4. Why Hexagons

This is the section most likely to be dismissed as aesthetics. It has hard reasons.

### Reason one: isoperimetric optimality

Hales' theorem already said it: among equal-area partitions of the plane, hexagons minimize total perimeter. On a knowledge map that means **the most cells for the least visual margin**. A square grid gives each cell 4 neighbours; a hexagon gives 6, and all six are **equidistant** from the centre. On a square grid the 4 orthogonal neighbours are at distance 1 and the 4 diagonal ones at $\sqrt{2}$ — a **41% directional bias**.

On a semantic map that bias becomes a visible artefact: two semantically close notes that happen to land on a diagonal look "further apart" than two on an orthogonal axis, when nothing of the sort is true. Hexagons remove the anisotropy.

### Reason two: topology preservation

Compressing $d$ dimensions into 2 always distorts. The Self-Organizing Map (Kohonen 1982) trades exact distances for **preserved topological adjacency**:

> Kohonen, T. (1982). *Self-organized formation of topologically correct feature maps.* Biological Cybernetics, 43(1), 59–69.

WaxGraph implements standard **batch Kohonen**: each epoch computes every sample's Best Matching Unit (BMU), then pulls samples toward their BMU and its neighbours with a Gaussian neighbourhood kernel, while learning rate and radius anneal exponentially. Initialization is not random but **spread along the first two principal components** — that cuts convergence from hundreds of epochs to tens, and makes runs reproducible.

The hexagon matters here too: **the 6-neighbourhood is isotropic**, so "pull toward neighbours" is not stronger in one direction. A square 8-neighbourhood systematically stretches the map along the diagonals.

### Reason three: U-Matrix as watershed

After training, the weight differences between adjacent cells form the **U-Matrix**:

> Ultsch, A. (1993). *Self-organizing neural networks for visualisation and classification.* In Information and Classification, Springer.

High U-Matrix values are **semantic watersheds** — the boundaries between regions. WaxGraph renders the U-Matrix directly as **hexagon border thickness**: thick on boundaries, thin inside regions. A single static image then expresses both "this is one region" and "this is where regions split", without extra contour lines.

### What topographic error = 0 means

Topographic error (Kiviluoto 1996) is defined per sample: if its first and second BMUs are **not adjacent on the grid**, that counts as one error. It measures whether the map tore apart things that should be neighbours.

Measured on the demo vault: **0.000**. That number deserves caution: 120 samples on a 5×7 = 35-cell grid is about 3.4 notes per cell, so tearing is still relatively unlikely. An early private corpus of roughly 1,600 notes gave a topographic error of 0.0205, but that corpus and run are not included here, so **treat it as an unverified private observation**; no public large-corpus estimate exists yet.

---

## 5. Retrieval: Why Not Vector Top-k

The map exists, the structure exists. Next question: what do we return when the user asks something?

The naive answer is vector top-k: embed the query, take the $k$ nearest notes by cosine. WaxGraph does not do this, for two reasons.

### Reason one: document-level vector similarity is a trap

This is something real corpora taught me.

Take a daily news feed (same topic, different days) and compute pairwise document-vector cosine: you get numbers like **0.957**. It looks like near-duplication, yet the content **changes every day**. The cause is **anisotropy**: pretrained embeddings squeeze most vectors into a narrow cone, so any two vectors have naturally high cosine.

Set a 0.95 dedup threshold and you delete the entire feed. Judge redundancy by mean document vectors and you conclude "90% of this vault is noise" — wrongly.

WaxGraph counters with **two orthogonal signals**:

1. **Centred cosine** — subtract the corpus mean vector first to remove the common direction; what remains is the real difference.
2. **Lexical effective rank after stripping boilerplate** — first detect lines recurring in ≥70% of documents (templates), strip them, then compute the effective rank of the TF-IDF matrix.

> Roy, O., & Vetterli, M. (2007). *The effective rank: A measure of effective dimensionality.* EUSIPCO.

Effective rank is the exponential of the entropy of normalized Gram eigenvalues:

$$
\text{erank}(\mathbf{M}) = \exp\left(-\sum_i \hat{\lambda}_i \ln \hat{\lambda}_i\right), \quad \hat{\lambda}_i = \frac{\lambda_i}{\sum_j \lambda_j}
$$

It answers: **how many independent dimensions do these vectors actually occupy?** If twelve weekly logs have effective rank 11.9, they are twelve distinct pieces of content, not one copy repeated twelve times.

Demo vault measurement: the `journal/` folder is **32% boilerplate lines**, yet effective rank after stripping is **11.9 / 12**, content redundancy about 1%. **That single diagnosis proves both "there is a template" and "the content is not duplicated"** — either metric alone would mislead.

### Reason two: graphs and vectors answer different questions

Vectors answer "which note looks most like the query". Graphs answer "where can I walk along relations". The former is fast but shallow, the latter slower but multi-hop.

WaxGraph uses **Personalized PageRank (PPR)**: seed on query hits, run a random walk with restart, obtain a relevance distribution over the graph.

> The direct source for this idea is HippoRAG 2 (Gutiérrez et al., ICML 2025), which maps hippocampal indexing theory (Teyler & DiScenna 1986) onto "entity graph plus PPR retrieval".

PPR's key advantage is **multi-hop with decay**: one step weighs $\alpha$, two steps $\alpha^2$, and so on, so it naturally prefers "near and strong, far and weak" without a hand-set hop limit. WaxGraph adds a hard `max_hops=2` purely to bound computation, not because the algorithm requires it.

### Reason three: partitioning, so the encyclopedia cannot drown the working notes

This one is specific to WaxGraph and comes from a very practical pain.

Suppose you ask "what did my API rate limit change to?". Your vault holds two project notes (saying 60/min) and two hundred encyclopedia entries, forty of which mention "rate limiting". Under plain PPR, **the encyclopedia wins on sheer mass** and pushes out the two project notes, because graph mass is dominated by encyclopedia volume.

The fix is to **split results into two zones**:

- **Main Zone**: project notes, decision records, currently valid facts. Returns the top $k$.
- **Bridge Zone**: encyclopedia and theoretical skeletons. **At most 3 entries, not counted against the main quota.**

The split is by node `category`: whatever categories you mark as foundation when building the graph (`waxgraph build … --foundation-categories reference`), not by score. With no foundation categories configured the results are a single ranked list — a plain vault with no metadata works out of the box. When enabled, **theory can never crowd out practice, but practice can always summon theory.** Demo vault measurement: with `reference` marked as foundation, for "索引策略 剥离模板" the main zone returns eight project/log notes and the bridge zone exactly three (map equation, effective rank, Shannon entropy), in 17 milliseconds.

### How seeds are chosen

PPR is only as good as its seeds. WaxGraph fuses two signals with **RRF (Reciprocal Rank Fusion)**:

- **FTS5 BM25**: literal matching. Extremely strong on exact terms, identifiers, proper nouns.
- **Name/alias matching**: normalized title, aliases, and filename. Extremely strong on "I know what that note is called".

The fusion formula is standard RRF:

$$
\text{score}(d) = \sum_{r \in \text{rankers}} \frac{1}{k + \text{rank}_r(d)}, \quad k = 20
$$

RRF's virtue is that **you never have to calibrate BM25 scores against name-match scores** — only ranks matter. That is the least effortful and most robust fusion available.

---

## 6. Metabolism: Why a Vault Must Forget

Last piece, and the most counter-intuitive: **a healthy knowledge base must actively forget.**

### Exponential energy decay

Each note carries an `energy`, initialized by ring (brood 0.90 / pollen 0.50 / honey 0.22 / logs 0.14). Every night:

$$
E \leftarrow \max(E_{\min},\ E \cdot \gamma), \quad \gamma = 0.96
$$

Retrieval hits add $0.08$; explicit acceptance adds $0.20$.

$\gamma = 0.96$ gives a half-life of about 17 days. That is not arbitrary: **it should be slightly shorter than your typical revisit interval for a topic.** If you touch something every two weeks it stays hot; if you have not touched it in three months it should sink.

### Three-ring migration needs hysteresis

With energy defined, migration is easy: high energy and frequent hits move up to pollen; low energy and long absence sink to honey.

But **bare thresholds oscillate**: a note hovering near the boundary flips ring every night, which makes "ring" meaningless.

The fix is **hysteresis**, exactly like a thermostat: the promote threshold (0.55) is far above the demote threshold (0.25). The 0.30 band in between is a **buffer**: once inside, stay put. This is the most basic anti-oscillation device in control theory, and it fits perfectly here.

### Validation-gated Hebbian learning

Automatic edges — especially "semantically similar" ones — are **hypotheses**. Hebb's original rule is "fire together, wire together":

> Hebb, D. O. (1949). *The Organization of Behavior.* Wiley.

Bare Hebbian rules are a disaster in a knowledge base: **the system guesses, believes itself, and reinforces itself.** A wrong hypothesis edge, merely by being carried along in a few retrievals, climbs to the same weight as a human-confirmed edge. That is hallucination self-reinforcement.

WaxGraph adds a gate:

- Hypothesis edges decay by 0.985 per night.
- **Two explicit acceptances from distinct actors** are required to promote to `verified` (an endorsement label, not proof of truth). `actor` is caller-supplied and not authenticated, so the server cannot stop one person from claiming two names.
- One rejection marks a hypothesis `expired` **immediately** (and a formerly verified edge is marked `retracted`) and writes the pair into `rejected_edges` — **that pair is never proposed again**. `trustee_review` is read-only and never votes on its own.
- Unverified and decayed below 0.20 for 60 days expires automatically.

Those four numbers (2, 1, 60, 0.20) came from experimentation on real corpora. The principle: **a hypothesis must pay the price of confirmation to become real, while a negation must be permanent and instantaneous.**

### Amortization: not every correction deserves to be solidified

There is a subtler problem: **if every correction is written into long-term memory, low-frequency noise will blow the system up.**

The criterion is amortization: one-off cost $C$, saving per task $s$, recurrence count $n$, then

$$
\text{worth solidifying} \iff C < s \cdot n
$$

Writing a validation script costs 6 minutes and saves 1 minute per task, so it must be used at least 7 times to pay back. **Corrections below that threshold belong in the "episodic experience" layer and must not be promoted to "skill" or "program".** This principle directly shapes WaxGraph's three-stage funnel: episodic experience → scoped skill → deterministic program, each level costlier and higher-gated than the last.

---

## 7. Engineering: Three Things I Insisted On, Three I Gave Up

Theory done. Now engineering — because **a theory only counts once it survives engineering.**

### Insistence one: zero mutation of source files

This is not fastidiousness, it is **the economics of trust**.

A tool that rewrites your notes provokes exactly two reactions: people do not dare use it, or they back up first — both mean it never really enters the workflow. A read-only tool can be removed by deleting `.waxgraph/`, returning to a completely clean state. **Reversibility is a precondition for adoption.**

The cost: every derived state must be rebuildable. That forced a good design in turn — `waxgraph.db` rebuilds from Markdown in a few hundred milliseconds, so it is naturally a *cache*, not a database. Corrupt it and delete it.

### Insistence two: zero dependencies

The graph, sleep engine, and MCP server are **pure Python standard library**, not even NumPy. Only topology analysis and embeddings use NumPy.

This is not showing off. The real reason: **the tool must run on other people's machines, on other Python versions, without a compiler.** A knowledge-base tool requiring `scipy` + `networkx` + `torch` has an install failure rate high enough that nobody tries twice.

The cost is that I hand-wrote: Sinkhorn optimal transport, PPR power iteration, Kohonen SOM, Infomap's $\Delta L$ increments, and the SQLite FTS5 query construction. That is roughly two thousand lines, every one of which I must guarantee myself. **It is the largest cost I paid on this project, and the most worthwhile.**

### Insistence three: offline by default

The default backend is TF-IDF plus truncated SVD (pure NumPy). After `pip install`, **no API key, no network, and you see your honeycomb map.**

The payoff is largest on first use: **the primacy effect happens within 60 seconds.** If the first run requires configuring a key, downloading a model, and paying a bill, most people never reach step two. Real neural embeddings (Ollama / OpenAI / precomputed npz) are an **optional upgrade**, not an entry barrier.

### Giving up one: no nested Infomap

As said: two levels suffice, nested gain is near zero at this scale. **I would rather spend the complexity budget elsewhere.**

### Giving up two: no incremental vector updates

When a note is added, WaxGraph does not update only its own vector — TF-IDF IDF is global, so one new document slightly changes every term weight. The current strategy is **incremental graph ingest, batched vector rebuild**.

That is entirely fine at a few hundred notes (rebuild under a second) but becomes a bottleneck at ten thousand. **This is a known debt, written down in the limitations.**

### Giving up three: no multi-user or permissions

Single user, single machine, single file. **Multi-tenancy doubles the complexity of every design decision**, and this tool is positioned as "my own vault".

---

## 8. Limitations: An Honest List

The easiest mistake in writing something paper-like is to list only strengths. Here is what I know to be weak.

**1. TF-IDF-SVD has limited semantic power.** It captures co-occurrence, not meaning. Paraphrase ("rate limiting" vs "throttling") escapes it. The default backend exists for *zero friction*, not for *best quality*. **Production use should switch to Ollama or OpenAI embeddings.**

**2. Curvature is a semantic approximation.** Admitted earlier: semantic distance replaces hop count, so values are not comparable to published ORC. The Sinkhorn entropy regularization $\varepsilon$ also systematically **underestimates the magnitude** of curvature (regularization smooths the transport plan). Read $\kappa$ as a **relative ranking signal**, not a physical quantity.

**3. SOM grid size is heuristic.** `choose_som_grid` uses a piecewise empirical formula by document count (≤35 → 4×5, ≤120 → 5×7, ≤350 → 8×10, ≤900 → 11×13, then grows with the corpus at roughly 6 notes per cell, with no fixed cap). It guarantees "2–6 notes per cell on average" but is not theoretically optimal. **The large-grid regime is not validated against a public benchmark yet.**

**4. Facts are not superseded automatically.** WaxGraph does not track which conclusion replaced which, and does not filter out old statements before a correction. When old and new claims coexist, retrieval can return both. **Inferring temporal relations automatically is one of the least reliable LLM tasks today, so this stays with the note author.**

**5. The vocabulary is corpus-local.** TF-IDF's dictionary covers only the current corpus; adding documents shifts every vector. So "cross-vault comparison" does not hold.

**6. No large-scale stress test yet.** The largest corpus inspected during development was a private ~1,600-note vault (not included in this repository). Memory footprint, PPR convergence, and FTS5 index build time at ten thousand notes are unknown.

---

## 9. Closing: Why This Is Worth Doing

Back to the three diseases.

**Ungardened wiki** — the cure is "let structure grow, then compute it for you". The map equation gives you a comparable number, so you no longer judge "is my vault messy" by feel.

**Edge bloat** — the cure is "hypotheses must earn trust, negation must be permanent". The validation gate makes the graph monotonically cleaner, never dirtier.

**Stale-fact contamination** — no cure here yet: WaxGraph does not track which conclusion superseded which, so old and new claims can both come back in retrieval. That is left to the note author.

And what the bees teach is the same thing in four phrasings: **do not design the global, design local rules; do not pursue completeness, pursue economy; do not keep state in heads, put it in a shared medium; do not resist decay, make decay part of the structure.**

The best state of a knowledge base is not "it has everything" but **"everything is findable, and whatever is found is correct"**. The first needs capacity. The second needs metabolism.

WaxGraph works on the second.

---

## References

1. Camazine, S. (1991). Self-organizing pattern formation on the combs of honey bee colonies. *Behavioral Ecology and Sociobiology*, 28(1), 61–76.
2. Cuturi, M. (2013). Sinkhorn distances: Lightspeed computation of optimal transport. *NeurIPS*.
3. Grassé, P.-P. (1959). La reconstruction du nid et les coordinations interindividuelles chez les termites. *Insectes Sociaux*, 6, 41–80.
4. Gutiérrez, B. J., et al. (2025). HippoRAG 2: From RAG to memory. *ICML*.
5. Hales, T. C. (2001). The honeycomb conjecture. *Discrete & Computational Geometry*, 25(1), 1–22.
6. Hebb, D. O. (1949). *The Organization of Behavior*. Wiley.
7. Kiviluoto, K. (1996). Topology preservation in self-organizing maps. *ICNN*.
8. Kohonen, T. (1982). Self-organized formation of topologically correct feature maps. *Biological Cybernetics*, 43(1), 59–69.
9. Li, A., & Pan, Y. (2016). Structural information and dynamical complexity of networks. *IEEE Transactions on Information Theory*, 62(6), 3290–3339.
10. Ollivier, Y. (2009). Ricci curvature of Markov chains on metric spaces. *Journal of Functional Analysis*, 256(3), 810–864.
11. Rissanen, J. (1978). Modeling by shortest data description. *Automatica*, 14(5), 465–471.
12. Rosvall, M., & Bergstrom, C. T. (2008). Maps of random walks on complex networks reveal community structure. *PNAS*, 105(4), 1118–1123.
13. Roy, O., & Vetterli, M. (2007). The effective rank: A measure of effective dimensionality. *EUSIPCO*.
14. Shannon, C. E. (1948). A mathematical theory of communication. *Bell System Technical Journal*, 27, 379–423.
15. Ultsch, A. (1993). Self-organizing neural networks for visualisation and classification. In *Information and Classification*, Springer.
16. Burt, R. S. (1992). *Structural Holes: The Social Structure of Competition*. Harvard University Press.
