"""Score blind labels against Opus (CHIVE mechanism_concreteness tags) - exp 53.

    python score.py                       # every labels/labels*.csv
    python score.py --labels labels/labels_A.csv labels/labels_B.csv

Practice findings are excluded. Two versions of each number:
  best_guess  - "unsure" replaced by the labeller's best guess
  no_unsure   - findings the labeller marked "unsure" on that label dropped
Per label: n, % agreement, Cohen's kappa with a bootstrap 95% CI over findings
(10,000 resamples, seed 0) and a confusion matrix (rows = labeller, cols = Opus),
overall and per model. With two or more labellers, also pairwise labeller agreement.
Writes results/score.md and results/score.csv.
"""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
B = 10_000


def kappa(a, b):
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    if len(a) == 0:
        return np.nan
    po = (a == b).mean()
    pa, pb = a.mean(), b.mean()
    pe = pa * pb + (1 - pa) * (1 - pb)
    return np.nan if pe >= 1 - 1e-12 else (po - pe) / (1 - pe)


def boot_kappa(a, b, rng):
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    n = len(a)
    if n < 2:
        return np.nan, np.nan
    idx = rng.integers(0, n, size=(B, n))
    A, Bm = a[idx], b[idx]
    po = (A == Bm).mean(1)
    pa, pb = A.mean(1), Bm.mean(1)
    pe = pa * pb + (1 - pa) * (1 - pb)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(pe >= 1 - 1e-12, np.nan, (po - pe) / (1 - pe))
    k = k[~np.isnan(k)]
    if len(k) < 0.5 * B:  # mostly undefined (e.g. one side constant)
        return np.nan, np.nan
    return tuple(np.percentile(k, [2.5, 97.5]))


def human_values(df, label, mode):
    v, g = df[label], df[f"{label}_guess"] if f"{label}_guess" in df else None
    if mode == "best_guess":
        val = np.where(v == "unsure", g, v) if g is not None else v
        keep = np.ones(len(df), bool)
    else:
        val = v.values
        keep = (v != "unsure").values
    return np.asarray(val) == "yes", keep


def load_labels(path, key):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    n_rows = len(df)
    df = df[(df.practice == "n") & (df.complete == "y")].copy()
    df["model"] = df.finding_id.map(lambda i: key[i]["model"])
    return df, n_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", nargs="*", default=None)
    ap.add_argument("--key", default=str(HERE / "sample" / "key.json"))
    ap.add_argument("--out", default=str(HERE / "results"))
    a = ap.parse_args()
    paths = [Path(p) for p in a.labels] if a.labels else sorted((HERE / "labels").glob("labels*.csv"))
    assert paths, "no label files found"
    key = json.loads(Path(a.key).read_text())
    findings_path = Path(a.key).parent / "findings.json"
    causes = json.loads(findings_path.read_text())["causes"] if findings_path.exists() else None
    n_main = sum(not v["practice"] for v in key.values())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    rows, md = [], []
    per = {}
    for path in paths:
        name = path.stem.removeprefix("labels").lstrip("_") or "default"
        df, _ = load_labels(path, key)
        per[name] = df
        if causes is None:
            causes = [c for c in df.columns if f"{c}_guess" in df.columns and c != "is_mistake"]
        labels = ["is_mistake"] + causes + ["none_of_these"]
        md.append(f"## Labeller: {name} ({len(df)} / {n_main} non-practice findings complete)\n")
        if len(df) < n_main:
            md.append(f"**Warning:** {n_main - len(df)} findings are not labelled yet.\n")
        opus = {}
        for lab in labels:
            if lab == "is_mistake":
                opus[lab] = df.finding_id.map(lambda i: bool(key[i]["is_mistake"])).values
            elif lab == "none_of_these":
                opus[lab] = df.finding_id.map(lambda i: not any(c in key[i]["categories"] for c in causes)).values
            else:
                opus[lab] = df.finding_id.map(lambda i, lab=lab: lab in key[i]["categories"]).values
        for mode in ("best_guess", "no_unsure"):
            md.append(f"### {name}: {mode.replace('_', ' ')}\n")
            md.append("| label | group | n | agreement | kappa [95% CI] | confusion (labeller rows yes/no × Opus cols yes/no) |")
            md.append("|---|---|---|---|---|---|")
            for lab in labels:
                if lab == "none_of_these":
                    h = (df.none_of_these == "yes").values
                    keep = np.ones(len(df), bool)
                else:
                    h, keep = human_values(df, lab, mode)
                for grp in ["all"] + sorted(df.model.unique()):
                    m = keep & ((df.model == grp).values if grp != "all" else True)
                    hh, oo = h[m], opus[lab][m]
                    rng = np.random.default_rng(0)
                    k = kappa(hh, oo)
                    lo, hi = boot_kappa(hh, oo, rng)
                    cm = [[int((hh & oo).sum()), int((hh & ~oo).sum())], [int((~hh & oo).sum()), int((~hh & ~oo).sum())]]
                    agree = (hh == oo).mean() if len(hh) else np.nan
                    rows.append(dict(labeller=name, mode=mode, label=lab, group=grp, n=int(m.sum()), agreement=agree,
                                     kappa=k, kappa_lo=lo, kappa_hi=hi, h_yes_o_yes=cm[0][0], h_yes_o_no=cm[0][1],
                                     h_no_o_yes=cm[1][0], h_no_o_no=cm[1][1]))
                    ks = "undefined" if np.isnan(k) else f"{k:.2f} [{lo:.2f}, {hi:.2f}]" if not np.isnan(lo) else f"{k:.2f} [CI undefined]"
                    md.append(f"| {lab} | {grp} | {int(m.sum())} | {agree * 100:.0f}% | {ks} | "
                              f"[[{cm[0][0]}, {cm[0][1]}], [{cm[1][0]}, {cm[1][1]}]] |")
            md.append("")
        md.append("Kappa is undefined when both sides give the same answer to every finding, and is 0 by construction "
                  "when only one side does (e.g. Opus's is_mistake, which is true for the whole mistakes-only sample); "
                  "use agreement there.\n")

    if len(per) >= 2:
        md.append("## Labeller vs labeller\n")
        for (n1, d1), (n2, d2) in itertools.combinations(per.items(), 2):
            j = d1.merge(d2, on=["finding_id", "model"], suffixes=("_1", "_2"))
            for mode in ("best_guess", "no_unsure"):
                md.append(f"### {n1} vs {n2}: {mode.replace('_', ' ')} ({len(j)} findings both labelled)\n")
                md.append("| label | group | n | agreement | kappa [95% CI] |")
                md.append("|---|---|---|---|---|")
                for lab in ["is_mistake"] + causes + ["none_of_these"]:
                    if lab == "none_of_these":
                        h1, h2 = (j.none_of_these_1 == "yes").values, (j.none_of_these_2 == "yes").values
                        keep = np.ones(len(j), bool)
                    else:
                        s1 = j[[f"{lab}_1", f"{lab}_guess_1"]].rename(columns={f"{lab}_1": lab, f"{lab}_guess_1": f"{lab}_guess"})
                        s2 = j[[f"{lab}_2", f"{lab}_guess_2"]].rename(columns={f"{lab}_2": lab, f"{lab}_guess_2": f"{lab}_guess"})
                        h1, k1 = human_values(s1, lab, mode)
                        h2, k2 = human_values(s2, lab, mode)
                        keep = k1 & k2
                    for grp in ["all"] + sorted(j.model.unique()):
                        m = keep & ((j.model == grp).values if grp != "all" else True)
                        a1, a2 = h1[m], h2[m]
                        k = kappa(a1, a2)
                        lo, hi = boot_kappa(a1, a2, np.random.default_rng(0))
                        agree = (a1 == a2).mean() if len(a1) else np.nan
                        rows.append(dict(labeller=f"{n1} vs {n2}", mode=mode, label=lab, group=grp, n=int(m.sum()),
                                         agreement=agree, kappa=k, kappa_lo=lo, kappa_hi=hi))
                        ks = "undefined" if np.isnan(k) else f"{k:.2f} [{lo:.2f}, {hi:.2f}]"
                        md.append(f"| {lab} | {grp} | {int(m.sum())} | {agree * 100:.0f}% | {ks} |")
                md.append("")

    (out / "score.md").write_text("\n".join(md))
    pd.DataFrame(rows).to_csv(out / "score.csv", index=False, float_format="%.4g")
    print("\n".join(md))
    print(f"\nwrote {out / 'score.md'} and {out / 'score.csv'}")


if __name__ == "__main__":
    main()
