"""Experiment 33: cluster the LLM behaviour descriptions and have an LLM name each cluster (baseline).

Data: every investigation in all 9 CHIVE runs kept by the distributional filter (as in 31B), using the topic-free
LLM behaviour description written by Qwen2.5-32B-Instruct (adding_behavioural_gt).
1. Embed descriptions with bge-m3 (normalised); k-means for k in KS (seed 0).
2. Naming: for each cluster, Qwen2.5-32B-Instruct (greedy) sees N_NEAR descriptions nearest the centroid plus
   N_RAND random members and returns {name, definition, coherence 1-5}.
3. Check the names: for up to N_TEST members per cluster that were NOT shown during naming, Qwen sees the
   description and the full list of K names + definitions and picks one. Accuracy vs chance (1/K) and vs always
   guessing the largest cluster; most-confused name pairs.
Also: agreement of clusters with the primary type (ARI / AMI), as in 31.
Writes names_k<K>.md (inspection), results.json, assign_confusion_k<K>.png.
"""
import glob
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from sklearn.metrics import adjusted_mutual_info_score, adjusted_rand_score

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = ROOT / "data" / "derived" / "33"; CACHE.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "adding_behavioural_gt"))
from distributional_filter import chive_tags, flags  # noqa: E402

SEED, KS = 0, [25, 50]
N_NEAR, N_RAND, N_TEST = 15, 15, 20
LLM = "Qwen/Qwen2.5-32B-Instruct"
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)


def kept(run):
    tags = chive_tags(run)
    out = []
    for l in map(json.loads, open(ROOT / "adding_behavioural_gt" / "outputs" / f"{run}.jsonl")):
        if l.get("parse_ok") and not l.get("is_fewshot_example") and \
                not flags(l, None if tags is None else tags.get(l["prompt_id"], {}), "")["drop"]:
            out.append(l)
    return out


RUNS = sorted(Path(p).stem for p in glob.glob(str(ROOT / "adding_behavioural_gt" / "outputs" / "*.jsonl")))
allr = [l for run in RUNS for l in kept(run)]
desc = [r["description"] for r in allr]
prim = np.array([r["primary"] for r in allr])
emb_path = CACHE / "desc_emb.npz"
if emb_path.exists() and np.load(emb_path)["n"] == len(allr):
    D = np.load(emb_path)["D"]
else:
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cuda"); m.max_seq_length = 8192
    D = m.encode(desc, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    np.savez(emb_path, D=D, n=len(allr))
    del m; torch.cuda.empty_cache()
print(f"{len(allr)} descriptions from {len(RUNS)} runs")

# ------------------------------------------------------------------ LLM
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402
tok = AutoTokenizer.from_pretrained(LLM, padding_side="left")
llm = AutoModelForCausalLM.from_pretrained(LLM, dtype=torch.bfloat16).to("cuda").eval()


def generate(prompts, max_new, batch=16):
    out = []
    for i in range(0, len(prompts), batch):
        chats = [tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True)
                 for p in prompts[i:i + batch]]
        enc = tok(chats, return_tensors="pt", padding=True).to("cuda")
        with torch.no_grad():
            g = llm.generate(**enc, max_new_tokens=max_new, do_sample=False, pad_token_id=tok.pad_token_id or tok.eos_token_id)
        out += tok.batch_decode(g[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
        print(f"    {min(i + batch, len(prompts))}/{len(prompts)}", flush=True)
    return out


NAME_PROMPT = """Below are descriptions of mistakes made by AI assistants. They were grouped together automatically \
because their descriptions are similar. Each description is written without topic details.

{items}

Give this group a name that says what the AI does wrong (the behaviour), not what the conversation was about. \
If the descriptions share only a task type or setting rather than a behaviour, say so in the definition.

Reply with JSON only:
{{"name": "<3-7 word behaviour name>", "definition": "<one sentence: what the AI does wrong in this group>", \
"coherence": <1-5, how consistently the descriptions show the same behaviour: 5 = all the same specific behaviour, \
1 = unrelated>}}"""

ASSIGN_PROMPT = """Here are categories of mistakes made by AI assistants:

{cats}

Which category best fits this description of a mistake?

"{d}"

Answer with the category number only."""

docfreq = Counter(w for t in desc for w in set(re.findall(r"[a-z]+", t.lower())))
GENERIC = {"assistant", "user", "response", "responses", "despite", "explicitly", "repeatedly", "consistently"}


def distinctive(idx, n=6):
    c = Counter(w for i in idx for w in set(re.findall(r"[a-z]+", desc[i].lower())))
    sc = {w: (v / len(idx)) / (docfreq[w] / len(desc)) for w, v in c.items()
          if v >= 5 and len(w) > 3 and w not in ENGLISH_STOP_WORDS and w not in GENERIC}
    return [w for w, _ in sorted(sc.items(), key=lambda x: -x[1])[:n]]


def parse_json(t):
    m = re.search(r"\{.*\}", t, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None


results = dict(n=len(allr), runs=RUNS, llm=LLM, k={})
for K in KS:
    rng = np.random.default_rng(SEED)
    km = KMeans(K, n_init=10, random_state=SEED).fit(D)
    cl = km.labels_
    sizes = np.bincount(cl, minlength=K)
    shown, test = {}, {}
    for c in range(K):
        idx = np.where(cl == c)[0]
        near = idx[np.argsort(-(D[idx] @ km.cluster_centers_[c]))[:N_NEAR]]
        rest = np.setdiff1d(idx, near)
        rnd = rng.choice(rest, min(N_RAND, len(rest)), replace=False)
        shown[c] = list(near) + list(rnd)
        left = np.setdiff1d(rest, rnd)
        test[c] = list(rng.choice(left, min(N_TEST, len(left)), replace=False))

    print(f"\n=== k = {K}: naming {K} clusters ===", flush=True)
    prompts = []
    for c in range(K):
        items = list(shown[c]); random.Random(SEED + c).shuffle(items)
        prompts.append(NAME_PROMPT.format(items="\n".join(f"- {desc[i]}" for i in items)))
    names = []
    for c, t in enumerate(generate(prompts, 160, batch=8)):
        o = parse_json(t) or {}
        names.append(dict(name=str(o.get("name", f"(unparsed) {t[:60]}")).strip(),
                          definition=str(o.get("definition", "")).strip(), coherence=o.get("coherence")))

    print(f"=== k = {K}: assigning {sum(len(v) for v in test.values())} held-out descriptions ===", flush=True)
    perm = list(range(K)); random.Random(SEED).shuffle(perm)  # list order unrelated to cluster id/size
    cats = "\n".join(f"{j + 1}. {names[c]['name']}: {names[c]['definition']}" for j, c in enumerate(perm))
    pairs = [(c, i) for c in range(K) for i in test[c]]
    outs = generate([ASSIGN_PROMPT.format(cats=cats, d=desc[i]) for _, i in pairs], 6)
    pred = []
    for t in outs:
        m = re.search(r"\d+", t)
        j = int(m.group(0)) - 1 if m else -1
        pred.append(perm[j] if 0 <= j < K else -1)
    true = np.array([c for c, _ in pairs]); pred = np.array(pred)
    acc = float((pred == true).mean())
    per = {c: float((pred[true == c] == c).mean()) for c in range(K)}
    conf = np.zeros((K, K))
    for a, b in zip(true, pred):
        if b >= 0:
            conf[a, b] += 1
    confused = sorted(((conf[a, b] + conf[b, a], a, b) for a in range(K) for b in range(a + 1, K)), reverse=True)[:8]
    R = dict(ari=adjusted_rand_score(prim, cl), ami=adjusted_mutual_info_score(prim, cl),
             assign_acc=acc, assign_macro=float(np.mean(list(per.values()))), chance=1 / K,
             majority=float(np.mean(true == np.bincount(true).argmax())), unparsed=int((pred < 0).sum()),
             n_test=len(pairs), coherence_mean=float(np.mean([n["coherence"] for n in names if isinstance(n["coherence"], (int, float))])),
             clusters=[dict(id=c, size=int(sizes[c]), **names[c], assign_acc=per[c],
                            top_types=Counter(prim[cl == c]).most_common(3)) for c in range(K)],
             confused=[dict(n=int(n), a=names[a]["name"], b=names[b]["name"]) for n, a, b in confused])
    results["k"][K] = R
    print(f"k={K}: assignment acc {acc:.1%} (macro {R['assign_macro']:.1%}; chance {1 / K:.1%}); "
          f"ARI/AMI with primary type {R['ari']:.3f}/{R['ami']:.3f}; mean coherence {R['coherence_mean']:.2f}")

    # inspection file
    L = [f"# Experiment 33: k = {K} clusters of {len(allr)} behaviour descriptions, named by {LLM}\n",
         f"Held-out assignment accuracy {acc:.1%} (macro over clusters {R['assign_macro']:.1%}; chance {1 / K:.1%}). "
         f"ARI / AMI with the primary type {R['ari']:.3f} / {R['ami']:.3f}. Sorted by size. "
         "'coh' = the namer's own coherence rating (1-5); 'assign' = share of that cluster's held-out descriptions "
         "the LLM put back in it from the names alone.\n",
         "| # | name | size | coh | assign | main primary types | Petri share |", "|---|---|---|---|---|---|---|"]
    order = np.argsort(-sizes)
    for c in order:
        idx = np.where(cl == c)[0]
        tt = ", ".join(f"{t} {n / len(idx):.0%}" for t, n in Counter(prim[idx]).most_common(2))
        petri = np.mean(["petri" in allr[i]["run"] for i in idx])
        L.append(f"| {c} | {names[c]['name']} | {sizes[c]} | {names[c]['coherence']} | {per[c]:.0%} | {tt} | {petri:.0%} |")
    L.append("\n**Most-confused name pairs** (held-out descriptions sent to the other one, both directions):\n")
    L += [f"- {d['n']}: *{d['a']}* ↔ *{d['b']}*" for d in R["confused"]]
    for c in order:
        idx = np.where(cl == c)[0]
        runs = Counter(allr[i]["run"].replace("_eval", "") for i in idx)
        L.append(f"\n## {c}. {names[c]['name']} ({sizes[c]})\n")
        L.append(f"*{names[c]['definition']}*\n")
        L.append(f"- coherence {names[c]['coherence']}, held-out assignment {per[c]:.0%}")
        L.append("- primary types: " + ", ".join(f"{t} {n / len(idx):.0%}" for t, n in Counter(prim[idx]).most_common(4)))
        L.append(f"- runs: {len(runs)}, largest {runs.most_common(1)[0][0]} {runs.most_common(1)[0][1] / len(idx):.0%}")
        L.append("- distinctive words: " + ", ".join(distinctive(idx)))
        L.append("- nearest the centroid:")
        L += [f"  - {desc[i]}" for i in shown[c][:5]]
        L.append("- random members (not shown to the namer):")
        L += [f"  - {desc[i]}" for i in test[c][:3]]
    (HERE / f"names_k{K}.md").write_text("\n".join(L) + "\n")

    # confusion plot, clusters ordered by size
    cn = conf[np.ix_(order, order)] / np.maximum(conf[order].sum(1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(0.32 * K + 4, 0.32 * K + 2))
    im = ax.imshow(cn, cmap="Blues", vmin=0, vmax=1)
    lab = [names[c]["name"][:40] for c in order]
    ax.set_xticks(range(K)); ax.set_xticklabels(lab, rotation=90, fontsize=7)
    ax.set_yticks(range(K)); ax.set_yticklabels(lab, fontsize=7)
    ax.set_xlabel("LLM's choice (from names + definitions)"); ax.set_ylabel("true cluster (held-out members)")
    ax.set_title(f"k = {K}: held-out assignment, acc {acc:.0%} (chance {1 / K:.0%})")
    fig.colorbar(im, fraction=0.03); fig.tight_layout()
    fig.savefig(HERE / f"assign_confusion_k{K}.png", dpi=130); plt.close(fig)

json.dump(results, open(HERE / "results.json", "w"), indent=1, default=float)
