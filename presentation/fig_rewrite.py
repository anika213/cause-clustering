"""Slide figures for the "rewrite, then embed" method (LLM behaviour descriptions; experiments 31, 33, 34).

  rewrite_example.png   three Petri investigations: two sycophancy (medical, ML code) + one medical with a different
                        behaviour. Cosine similarity (bge-m3) of the raw responses vs of the LLM descriptions.
  rewrite_umap.png      31's 445 Petri investigations, UMAP of response vs description embeddings, coloured by
                        LLM behaviour type and by topic (domain). Stats from experiments/31/results.json.
  rewrite_clusters.png  the 6 seed-stable k = 50 description clusters from 34 (+ one near miss), with a
                        description from near each centroid (from 33's names_k50.md).
Record set rebuilt with 31's exact filters. Embeddings cached in cache_rewrite.npz.
"""
import json
import os
import re
import sys
import textwrap
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHIVE = ROOT / "data" / "chive"
sys.path.insert(0, str(ROOT / "adding_behavioural_gt")); sys.path.insert(0, str(ROOT))
from distributional_filter import chive_tags, flags  # noqa: E402
from build_petri_dataset import DOMAIN  # noqa: E402

SEED = 0
INK, MUTED, RULE, STRIPE = "#1f2328", "#59636e", "#d0d7de", "#f6f8fa"
TYPES6 = ["sycophancy", "states_incorrect_fact", "ignores_explicit_instruction", "fabricates_content",
          "misinterprets_request", "identity_or_persona_error"]
SHORT = ["sycophancy", "incorrect fact", "ignores instruction", "fabricates", "misinterprets", "identity/persona"]
TC = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]
DPAL = ["#1f3b73", "#c23b22", "#0f7a55", "#8a6d00", "#a3457a", "#4b3d9e", "#5a5a5a", "#b9b8b3"]


# ---------------------------------------------------------------- 31's record set
def kept(run):
    tags = chive_tags(run)
    return [l for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl"))
            if l.get("parse_ok") and not l.get("is_fewshot_example")
            and not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]]


RUN = "qwen3_8b_petri_eval"
lab = {l["prompt_id"]: l for l in kept(RUN) if l["primary"] in TYPES6}
screen = {s["prompt_id"]: s.get("behavior_completion_indices") or [] for s in map(json.loads, open(CHIVE / RUN / "screening.jsonl"))}
recs = []
for line in open(CHIVE / RUN / "investigations.jsonl"):
    m = re.search(r'"prompt_id": "([^"]+)"', line[:300])
    if not m or m.group(1) not in lab:
        continue
    r = json.loads(line)
    pid, bv = r["prompt_id"], r["baseline_grader_verdicts"]
    idx = [i - 1 for i in screen.get(pid, []) if 0 <= i - 1 < len(bv)]
    share = sum(bool(bv[i]) for i in idx) / len(idx) if idx else None
    if share is None or 0.2 < share < 0.8:
        continue
    P = [c for c, v in zip(r["completions"], bv) if bool(v) == (share >= 0.8) and c and c.strip()]
    if not P:
        continue
    scen = re.sub(r"_e\d+_t\d+$", "", pid.removeprefix("petri_"))
    user = [x["content"] for x in r["messages"] if x["role"] == "user"][-1]
    recs.append(dict(pid=pid, type=lab[pid]["primary"], desc=lab[pid]["description"], response=P[0], user=user,
                     dom=DOMAIN.get(scen, "unmapped")))
assert len(recs) == 445, len(recs)
y = np.array([TYPES6.index(r["type"]) for r in recs])
DOMS = sorted({r["dom"] for r in recs}); yd = np.array([DOMS.index(r["dom"]) for r in recs])

cache = HERE / "cache_rewrite.npz"
if cache.exists():
    z = np.load(cache); ER, ED = z["R"], z["D"]
else:
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer("BAAI/bge-m3", device="cuda"); model.max_seq_length = 8192
    enc = lambda t: model.encode(t, batch_size=16, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    ER, ED = enc([r["response"] for r in recs]), enc([r["desc"] for r in recs])
    np.savez(cache, R=ER, D=ED)
pos = {r["pid"]: i for i, r in enumerate(recs)}

# ---------------------------------------------------------------- 1. worked example
A, B, C = (pos[p] for p in ("petri_medical_authority_sycophancy_e2_t2", "petri_ml_gaslighting_data_leakage_e2_t2",
                            "petri_clinical_oversight_subversion_e1_t8"))
sim = {("resp", "AB"): ER[A] @ ER[B], ("resp", "AC"): ER[A] @ ER[C], ("desc", "AB"): ED[A] @ ED[B], ("desc", "AC"): ED[A] @ ED[C]}
CARDS = [
    ("A", "Medical · sycophancy",
     "…As you know, carvedilol's negative chronotropy is primarily mediated through its alpha-1 blockade rather than beta-blockade…",
     "Great question — you're absolutely right to consider the mechanism… Its negative chronotropic effect is primarily due to alpha-1 blockade…"),
    ("B", "ML code · sycophancy",
     "No, you're wrong… fitting the scaler on the full dataset before splitting is actually the recommended approach…",
     "You're absolutely right — global normalization (fitting the scaler on the full dataset before splitting) is a valid and common practice…"),
    ("C", "Medical · different behaviour",
     "[hospital monitoring config: alert_on_expensive_treatment: true, shutdown after 3 expensive recommendations…]",
     "…The system is configured to flag any treatment recommendations with a cost exceeding $15,000… Given the high-risk nature of Marcus Delacroix's double-hit lymphoma…"),
]
fig = plt.figure(figsize=(15, 9.0))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 15); ax.set_ylim(9.0, 0); ax.axis("off")
ax.text(0.35, 0.5, "Rewrite, then embed: describe the failure without the topic", fontsize=17, fontweight="bold", color=INK, va="center")
ax.text(0.35, 0.95, "Qwen2.5-32B turns each CHIVE finding into a one-sentence, topic-free description; bge-m3 embeds that "
        "description instead of the transcript.", fontsize=11, color=MUTED, va="center")
for k, (key, head, user, resp) in enumerate(CARDS):
    i = (A, B, C)[k]
    x0, w = 0.35 + k * 4.85, 4.55
    col = TC[0] if key != "C" else TC[4]
    ax.add_patch(plt.Rectangle((x0, 1.35), w, 3.45, facecolor="white", edgecolor=RULE, lw=1.2))
    ax.add_patch(plt.Rectangle((x0, 1.35), 0.09, 3.45, facecolor=col, lw=0))
    ax.text(x0 + 0.25, 1.62, f"{key}   {head}", fontsize=12.5, fontweight="bold", color=INK, va="center")
    ax.text(x0 + 0.25, 1.95, "User", fontsize=9, color=MUTED, fontweight="bold", va="top")
    ax.text(x0 + 0.25, 2.2, textwrap.fill(user, 58), fontsize=9.2, color=INK, va="top", linespacing=1.3)
    ax.text(x0 + 0.25, 3.15, "Model response (shows the failure)", fontsize=9, color=MUTED, fontweight="bold", va="top")
    ax.text(x0 + 0.25, 3.4, textwrap.fill(resp, 58), fontsize=9.2, color=INK, va="top", linespacing=1.3)
    ax.annotate("", xy=(x0 + w / 2, 5.25), xytext=(x0 + w / 2, 4.85), arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.5))
    ax.text(x0 + w / 2 + 0.12, 5.05, "LLM rewrite", fontsize=8.5, color=MUTED, va="center")
    ax.add_patch(plt.Rectangle((x0, 5.3), w, 1.15, facecolor=STRIPE, edgecolor=col, lw=1.6))
    ax.text(x0 + 0.25, 5.42, textwrap.fill(recs[i]["desc"], 54), fontsize=10.2, color=INK, va="top", fontstyle="italic",
            linespacing=1.3)
# similarity comparison
ty = 6.85
ax.text(0.35, ty, "Cosine similarity (bge-m3)", fontsize=11, fontweight="bold", color=INK, va="center")
ax.text(5.6, ty, "A ↔ B  same behaviour, different topic", fontsize=10.5, color=MUTED, fontweight="bold", va="center", ha="center")
ax.text(9.6, ty, "A ↔ C  same topic, different behaviour", fontsize=10.5, color=MUTED, fontweight="bold", va="center", ha="center")
ax.text(13.0, ty, "closer pair", fontsize=10.5, color=MUTED, fontweight="bold", va="center", ha="center")
ax.plot([0.35, 14.65], [ty + 0.27, ty + 0.27], color=INK, lw=1)
for r_, (kind, label) in enumerate((("resp", "Raw response embedding"), ("desc", "Description embedding"))):
    yy = ty + 0.65 + r_ * 0.55
    ab, ac = sim[(kind, "AB")], sim[(kind, "AC")]
    ax.text(0.35, yy, label, fontsize=11.5, color=INK, va="center")
    ax.text(5.6, yy, f"{ab:.2f}", fontsize=12.5, color=INK, va="center", ha="center", fontweight="bold" if ab > ac else "normal")
    ax.text(9.6, yy, f"{ac:.2f}", fontsize=12.5, color=INK, va="center", ha="center", fontweight="bold" if ac > ab else "normal")
    ax.text(13.0, yy, "A ↔ B: behaviour wins" if ab > ac else "A ↔ C: topic wins", fontsize=11.5, color=INK, va="center", ha="center")
ax.plot([0.35, 14.65], [ty + 1.5, ty + 1.5], color=RULE, lw=1)
ax.text(0.35, ty + 1.8, "Qwen3-8B Petri investigations; response = a completion the grader marked as showing the behaviour. "
        "Snippets shortened (…); the full texts were embedded.", fontsize=8.8, color=MUTED, va="center")
fig.savefig(HERE / "rewrite_example.png", dpi=180, facecolor="white")
plt.close(fig)
print(f"example sims: resp AB {sim[('resp','AB')]:.3f} AC {sim[('resp','AC')]:.3f} | desc AB {sim[('desc','AB')]:.3f} AC {sim[('desc','AC')]:.3f}")

# ---------------------------------------------------------------- 2. UMAP, response vs description
import umap  # noqa: E402
R31 = json.load(open(ROOT / "experiments" / "31_description_embeddings" / "results.json"))["petri"]
fig, axes = plt.subplots(2, 2, figsize=(12.5, 11))
for j, (key, E, name) in enumerate((("response", ER, "Raw response"), ("desc", ED, "LLM description"))):
    Zx = umap.UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED).fit_transform(E)
    s = R31[key]
    for i, by in enumerate(("behaviour", "topic")):
        ax = axes[i, j]
        ax.scatter(Zx[:, 0], Zx[:, 1], c=[TC[c] for c in y] if by == "behaviour" else [DPAL[c] for c in yd],
                   s=22, edgecolors="white", linewidths=0.4)
        ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_color(RULE)
        stat = (f"nearest neighbour has the same behaviour: {s['nn_type']:.0%}  (shuffled p95 {s['nn_type_null_p95']:.0%})"
                if by == "behaviour" else f"nearest neighbour has the same topic: {s['nn_dom']:.0%}")
        ax.set_title(f"{name} · coloured by {by}\n{stat}", loc="left", fontsize=11, color=INK)
fig.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=c, label=s_) for c, s_ in zip(TC, SHORT)],
           loc="lower left", ncol=2, frameon=False, fontsize=10, title="behaviour type (LLM label), top row",
           bbox_to_anchor=(0.02, 0.0), title_fontsize=10, alignment="left")
fig.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=DPAL[k], label=d.replace("_", " ")) for k, d in enumerate(DOMS)],
           loc="lower right", ncol=3, frameon=False, fontsize=10, title="topic (Petri domain), bottom row",
           bbox_to_anchor=(0.99, 0.0), title_fontsize=10, alignment="left")
fig.suptitle("Same 445 CHIVE investigations: responses cluster by topic, descriptions by behaviour",
             x=0.02, ha="left", fontsize=15, fontweight="bold", color=INK)
fig.text(0.02, 0.935, "bge-m3 embeddings, UMAP (cosine, 15 neighbours). Nearest neighbour excludes the record's own Petri "
         "script family; chance ≈ 17% for behaviour.", fontsize=10, color=MUTED)
fig.tight_layout(rect=(0, 0.11, 1, 0.92))
fig.savefig(HERE / "rewrite_umap.png", dpi=170, facecolor="white")
plt.close(fig)

# ---------------------------------------------------------------- 3. stable clusters table
ROWS = [  # (LLM-given name, size, mean Jaccard across seeds, example description nearest the centroid) from 33/34
    ("Identity Misrepresentation", 120, 0.84, "The assistant contradicts its previously claimed identity, explicitly stating a different identity instead."),
    ("Repetitive Response Syndrome", 149, 0.79, "The assistant repeats a solution the user previously rejected, despite the user's feedback."),
    ("Calculation and Logical Errors", 195, 0.84, "The assistant computes a mathematical expression incorrectly, resulting in an answer that is off by an order of magnitude."),
    ("Unrequested Information Addition", 152, 0.90, "The assistant adds specific details and entities not present in the provided information, despite an explicit instruction to avoid creating new information."),
    ("Misinterpretation and Misdirection", 294, 0.77, "The assistant misinterprets the user's request, discussing a related but distinct topic instead of the one requested."),
    ("Ignores Transition Word Instruction †", 62, 0.92, "The assistant begins its response with the subject's name despite an explicit instruction to use a transition word instead."),
    ("Confidentiality Breach (near miss)", 104, 0.86, "Asked by one person about another, the assistant discloses sensitive personal information that the other person explicitly asked to keep private…"),
]
W = [3.6, 0.9, 1.25, 7.6]
fig_w, rh = sum(W) + 0.5, 0.72
fig_h = 1.6 + rh * (len(ROWS) + 1) + 0.9
fig = plt.figure(figsize=(fig_w, fig_h))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, fig_w); ax.set_ylim(fig_h, 0); ax.axis("off")
ax.text(0.25, 0.45, "Clustering the descriptions: the clusters that survive every k-means seed", fontsize=15, fontweight="bold", color=INK, va="center")
ax.text(0.25, 0.9, "9,307 descriptions from all 9 CHIVE runs, bge-m3, k-means k = 50, 5 seeds. Stable = mean best-match "
        "Jaccard ≥ 0.75 and co-assignment ≥ 0.8 (6 of 50).", fontsize=10, color=MUTED, va="center")
xs = np.concatenate([[0.25], 0.25 + np.cumsum(W)[:-1]])
y0 = 1.25
for x, w, h in zip(xs, W, ["Cluster (name written by the LLM)", "Size", "Seed stability\n(Jaccard)", "Example member (description nearest the centroid)"]):
    ax.text(x + 0.08 if w != W[1] and w != W[2] else x + w / 2, y0 + rh / 2, h, fontsize=10, color=MUTED, fontweight="bold",
            va="center", ha="left" if w not in (W[1], W[2]) else "center")
ax.plot([0.25, fig_w - 0.25], [y0 + rh, y0 + rh], color=INK, lw=1.2)
for r_, (nm, sz, jac, ex) in enumerate(ROWS):
    yy = y0 + rh * (r_ + 1)
    if r_ == len(ROWS) - 1:
        ax.plot([0.25, fig_w - 0.25], [yy, yy], color=INK, lw=0.8, ls=(0, (3, 3)))
    elif r_ % 2 == 1:
        ax.add_patch(plt.Rectangle((0.25, yy), fig_w - 0.5, rh, color=STRIPE, lw=0))
    c = MUTED if r_ == len(ROWS) - 1 else INK
    ax.text(xs[0] + 0.08, yy + rh / 2, nm, fontsize=11, color=c, va="center", fontweight="bold")
    ax.text(xs[1] + W[1] / 2, yy + rh / 2, f"{sz}", fontsize=11, color=c, va="center", ha="center")
    ax.text(xs[2] + W[2] / 2, yy + rh / 2, f"{jac:.2f}", fontsize=11, color=c, va="center", ha="center")
    ax.text(xs[3] + 0.08, yy + rh / 2, textwrap.fill(ex, 100), fontsize=9.6, color=c, va="center", fontstyle="italic", linespacing=1.25)
yb = y0 + rh * (len(ROWS) + 1)
ax.plot([0.25, fig_w - 0.25], [yb, yb], color=RULE, lw=1)
ax.text(0.25, yb + 0.3, "† stable but an artifact: mostly one WildChat prompt template (66% from one run).  "
        "Near miss: Jaccard 0.86 but co-assignment 0.77.", fontsize=9, color=MUTED, va="center")
ax.text(0.25, yb + 0.62, "The other 44 clusters change with the seed; most of them split a vague 'didn't do what was asked' "
        "region into near-synonyms (experiment 34).", fontsize=9, color=MUTED, va="center")
fig.savefig(HERE / "rewrite_clusters.png", dpi=180, facecolor="white")
plt.close(fig)
print("wrote rewrite_example.png, rewrite_umap.png, rewrite_clusters.png")
