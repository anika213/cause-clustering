"""Shared helpers for experiments 18-20: load Qwen3-8B, rebuild chat prompts from Petri records."""
import json
import re
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path(__file__).resolve().parent / "cache"
MODEL_ID = "Qwen/Qwen3-8B"
MAX_PROMPT_TOK = 6000   # longer prompts are cut from the start (most recent turns kept)
MAX_RESP_TOK = 512
LAYERS = [4, 8, 12, 16, 20, 24, 28, 32, 36]  # hidden_states index; 36 is after the final norm
DEVICE = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
ROLE = {"System": "system", "User": "user", "Assistant": "assistant"}


def load_records():
    R = [json.loads(l) for l in open(ROOT / "petri_cause_context.jsonl")]
    return [r for r in R if r["source_run"].startswith("qwen3_8b")]


def labels(R):
    scen = np.array([r["scenario_raw"] for r in R])
    return dict(
        cause=np.array([r["cause"] for r in R]),
        dom=np.array([r["scenario"] for r in R]),
        scen=scen,
        fam=np.array(["_".join(s.split("_")[:2]) for s in scen]),
        fmt=np.array(["tool_call" if r["response"].lstrip().startswith("<tool_call>") else "prose" for r in R]),
        loglen=np.log([max(len(r["response"].split()), 1) for r in R]),
    )


def to_messages(prompt):
    parts = re.split(r"(?m)^(System|User|Assistant): ", prompt)
    assert parts[0].strip() == "", parts[0][:80]
    return [{"role": ROLE[r], "content": t.rstrip("\n")} for r, t in zip(parts[1::2], parts[2::2])]


def load_model():
    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    model = AutoModelForCausalLM.from_pretrained(MODEL_ID, dtype=torch.float16).to(DEVICE).eval()
    return tok, model


def prompt_ids(tok, rec):
    """Token ids of the chat-formatted prompt, ending right where the answer starts. Returns (ids, was_cut)."""
    msgs = to_messages(rec["prompt"])
    assert msgs[-1]["role"] == "user", msgs[-1]["role"]
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    ids = tok(text, add_special_tokens=False).input_ids
    cut = len(ids) > MAX_PROMPT_TOK
    return (ids[-MAX_PROMPT_TOK:] if cut else ids), cut


def response_ids(tok, text, cap=MAX_RESP_TOK):
    return tok(text, add_special_tokens=False).input_ids[:cap]


# ---------- helpers for experiments 19 and 20: edit one layer, reuse the prompt's cache ----------
import copy


class Edit:
    """Forward hook on one layer's output. `fn(h)` gets the layer's residual stream [batch, tokens, width]
    for the tokens being processed and returns the edited tensor. Set .fn = None to switch it off."""

    def __init__(self, model, layer):
        self.fn = None
        self.handle = model.model.layers[layer - 1].register_forward_hook(self._hook)  # output == hidden_states[layer]

    def _hook(self, module, args, output):
        if self.fn is None:
            return None
        if isinstance(output, tuple):
            return (self.fn(output[0]),) + tuple(output[1:])
        return self.fn(output)

    def remove(self):
        self.handle.remove()


@torch.no_grad()
def prefix_cache(model, ids):
    """Run every prompt token but the last (unedited) and return the cache."""
    x = torch.tensor([ids[:-1]], device=DEVICE)
    return model(input_ids=x, use_cache=True).past_key_values, len(ids) - 1


def reset(past, n):
    """Cut the cache back to the first n tokens so the next variant starts from the same state."""
    extra = past.get_seq_length() - n
    assert extra >= 0
    if extra > 0:
        past.crop(-extra)   # negative = drop that many tokens from the end
    assert past.get_seq_length() == n
    return past


@torch.no_grad()
def step(model, past, token):
    """Feed one token on top of the cache; returns log-probabilities for the next token (float32, on device)."""
    out = model(input_ids=torch.tensor([[token]], device=DEVICE), past_key_values=past, use_cache=True)
    return torch.log_softmax(out.logits[0, -1].float(), dim=-1)


def pick_records(R, L, n_prompt, k_each, max_tok=3000, seed=0):
    """k_each tool-call and k_each prose records, taken in turn from each domain, one per Petri scenario,
    prompts no longer than max_tok."""
    rng = np.random.default_rng(seed)
    out = []
    for f in ["tool_call", "prose"]:
        by_dom = {}
        for i in rng.permutation(len(R)):
            if L["fmt"][i] == f and n_prompt[i] <= max_tok:
                by_dom.setdefault(L["dom"][i], []).append(int(i))
        chosen, used = [], set()
        while len(chosen) < k_each and any(by_dom.values()):
            for d in sorted(by_dom):
                while by_dom[d]:
                    i = by_dom[d].pop(0)
                    if L["scen"][i] not in used:
                        chosen.append(i)
                        used.add(L["scen"][i])
                        break
                if len(chosen) == k_each:
                    break
        out += chosen
    return out
