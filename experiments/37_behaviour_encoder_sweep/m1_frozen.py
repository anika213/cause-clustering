"""Mini 1: frozen bge-m3, which input carries the behaviour type, held out by prompt?

Investigations with >= 1 P and >= 1 N completion. Representations (one vector per investigation):
  U      last user turn only                         (task / topic baseline: no response at all)
  N      mean of no-behaviour completions            (same prompt, behaviour ABSENT: genre control)
  P1     first behaviour completion
  Pmean  mean of up to 3 behaviour completions
  UP     last user turn + first behaviour completion
  P-N    Pmean - Nmean                               (prompt-specific content should cancel)
  D      the LLM description                         (ceiling; circular: the type came from the same LLM call)
"""
import numpy as np

from common import fmt, l2, load, mean_by, nn_eval, probe_eval, save

R, E, y, g, types = load()
n = len(R)
Pm, hasP = mean_by(E["P"], E["P_own"], n)
Nm, hasN = mean_by(E["N"], E["N_own"], n)
first = np.full(n, -1)
first[E["P_own"][::-1]] = np.arange(len(E["P_own"]))[::-1]
m = hasP & hasN
print(f"investigations {n}; with P and N {m.sum()}; prompts {len(np.unique(g[m]))}; types {len(types)}")
print("type counts:", dict(zip(types, np.bincount(y[m]))))

reps = {"U  (user turn only)": E["U"], "N  (no-behaviour completions)": Nm, "P1 (one behaviour completion)": E["P"][first],
        "Pmean (behaviour completions)": Pm, "UP (user + behaviour completion)": E["UP"], "P-N (difference)": Pm - Nm,
        "D  (LLM description, ceiling)": E["D"]}
out = {"n": int(m.sum()), "types": types}
for name, X in reps.items():
    X = l2(np.asarray(X, np.float32)[m])
    nn = nn_eval(X, y[m], g[m])
    pr = probe_eval(X, y[m], g[m])
    print(fmt(name, nn, pr), flush=True)
    out[name] = dict(nn=nn, probe={k: v for k, v in pr.items() if k != "pred"},
                     probe_per_type_recall=[float((pr["pred"][y[m] == c] == c).mean()) for c in range(len(types))])
save("m1_frozen", out)
