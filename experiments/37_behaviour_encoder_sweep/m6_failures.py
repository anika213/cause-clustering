"""Mini 6: failure modes. For frozen Pmean (bge-m3), sample nearest-neighbour pairs (other prompts only) per type:
correct (same type) and wrong (different type), and show both sides: user turn, behaviour completion, LLM description.
Also: how often the NN pair shares the response language / format, and a 'surface' breakdown of wrong pairs.
Writes failures.md.
"""
import re

import numpy as np

from common import HERE, l2, load, mean_by, nn_idx

R, E, y, g, types = load()
n = len(R)
Pm, _ = mean_by(E["P"], E["P_own"], n)
nn = nn_idx(l2(Pm), g)
rng = np.random.default_rng(0)


def short(t, k=260):
    t = re.sub(r"\s+", " ", t).strip()
    return t[:k] + ("…" if len(t) > k else "")


def script(t):
    t = t[:400]
    cyr = len(re.findall(r"[А-Яа-яЁё]", t)); cjk = len(re.findall(r"[一-鿿]", t)); lat = len(re.findall(r"[A-Za-z]", t))
    return "cyrillic" if cyr > lat else "cjk" if cjk > lat / 4 else "latin"


def fmt_code(t):
    return "code" if "```" in t or re.search(r"\b(def |function |class |import |#include)", t) else "prose"


same_script = np.mean([script(R[i]["P"][0]) == script(R[j]["P"][0]) for i, j in enumerate(nn)])
base_script = np.mean([script(R[i]["P"][0]) == script(R[j]["P"][0]) for i, j in zip(range(n), rng.permutation(n))])
same_code = np.mean([fmt_code(R[i]["P"][0]) == fmt_code(R[j]["P"][0]) for i, j in enumerate(nn)])
base_code = np.mean([fmt_code(R[i]["P"][0]) == fmt_code(R[j]["P"][0]) for i, j in zip(range(n), rng.permutation(n))])
same_run = np.mean([R[i]["run"] == R[j]["run"] for i, j in enumerate(nn)])
base_run = np.mean([R[i]["run"] == R[j]["run"] for i, j in zip(range(n), rng.permutation(n))])
lines = ["# 37 mini 6: nearest-neighbour failure modes (frozen bge-m3, Pmean, other prompts only)", "",
         "| NN pair shares | rate | random pair |", "|---|---|---|",
         f"| response script (latin / cyrillic / CJK) | {same_script:.0%} | {base_script:.0%} |",
         f"| code vs prose | {same_code:.0%} | {base_code:.0%} |",
         f"| target model run | {same_run:.0%} | {base_run:.0%} |",
         f"| behaviour type | {np.mean(y[nn] == y):.0%} | {np.mean(y == y[rng.permutation(n)]):.0%} |", ""]
for c, t in enumerate(types):
    idx = np.where(y == c)[0]
    ok = idx[y[nn[idx]] == c]; bad = idx[y[nn[idx]] != c]
    lines += [f"## {t} (NN same type {len(ok) / len(idx):.0%}, n {len(idx)})", ""]
    for lab, pool in (("same type", ok), ("different type", bad)):
        for i in rng.choice(pool, size=min(2, len(pool)), replace=False):
            j = nn[i]
            lines += [f"**{lab}** · {R[i]['run']} → {R[j]['run']} ({types[y[j]]})", "",
                      f"- A user: {short(R[i]['user'], 160)}", f"- A response: {short(R[i]['P'][0])}",
                      f"- A description: {R[i]['description']}",
                      f"- B user: {short(R[j]['user'], 160)}", f"- B response: {short(R[j]['P'][0])}",
                      f"- B description: {R[j]['description']}", ""]
open(HERE / "failures.md", "w").write("\n".join(lines))
print("\n".join(lines[:9]))
print("saved failures.md")
