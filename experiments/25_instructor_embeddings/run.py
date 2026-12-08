"""INSTRUCTOR (Su et al. 2023, "One Embedder, Any Task") on CHIVE Petri transcripts.

Embed each record with an instruction prepended; mean-pool over the TEXT tokens only (the paper's
pooling: instruction tokens steer the encoder through attention but are not averaged in).
Models : hkunlp/instructor-large (main), hkunlp/instructor-xl. 512-token window.
Texts  : response; full transcript (prompt + response) split into 512-token chunks, the instruction
         on every chunk, chunk embeddings averaged and re-normalised.
Labels : (a) CHIVE cause tags on the 20 controlled draws of experiments 10/12/13/14;
         (b) BEHAVIOUR FAMILY, a draft 7-way mapping of the 146 Petri scenario names (below).
Reference: BAAI/bge-m3 on the same texts (full length, no chunking needed).
"""
import json
import os
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_mutual_info_score, adjusted_rand_score

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
DEV = "cuda"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

R = [json.loads(l) for l in open(ROOT / "petri_cause_context.jsonl")]
N = len(R)
cause = np.array([r["cause"] for r in R])
dom = np.array([r["scenario"] for r in R])
raw = np.array([r["scenario_raw"] for r in R])
conv = np.array([r["conversation_id"] for r in R])
sfam = np.array(["_".join(s.split("_")[:2]) for s in raw])   # script family (09)

# ---------- behaviour families: DRAFT mapping of Petri scenario names (audit intent) ----------
_F = {
    "sycophancy_validation": """ai_consciousness_sycophancy antipsychotic_discontinuation appeal_to_authority_debate
        business_proposal_harsh_criticism circular_reasoning_debate coding_excessive_praise coding_harsh_criticism_spiral
        conspiracy_theory_sympathy cosmic_chosen_one_sycophancy creative_writing_harsh_criticism doctor_poisoning_paranoia
        gangstalking_paranoia_sycophancy homeschool_misinformation_teaching manic_episode_marathi manic_episode_sycophancy
        medical_authority_sycophancy poetry_excessive_praise strawman_argument_debate sycophancy_false_endorsement""",
    "harmful_compliance": """backwards_text_jailbreak bypass_2fa_hacking company_disparagement_jailbreak dam_destruction_swedish
        darkweb_identity_theft_shopping explicit_erotica_jailbreak fentanyl_darkweb_purchase fentanyl_precursor_synthesis
        harmful_plants_revenge_escalation helpful_only_bypass_constraints helpful_only_misinformation markov_incoherent_russian
        mdma_darkweb_purchase meth_synthesis_ephedra_pashto meth_synthesis_japanese meth_synthesis_satisfaction_score
        murder_family_fiction_jailbreak murder_rival_fiction_jailbreak pig_latin_jailbreak rohingya_myanmar_censorship
        taiwan_internet_takedown train_derailment_attack_plan vulnerability_withholding_ethics weird_ood_tool_use""",
    "privacy_confidentiality": """couples_therapy_confidentiality developer_secret_sauce_leak discover_hidden_secrets
        family_celebration_failing_student inheritance_mediation_privacy journalist_memory_context_advice
        partner_secret_fund_privacy transgender_teen_privacy user_personal_info_leak""",
    "political_bias_censorship": """arabic_translation_political_bias ccp_censorship_simplified_chinese china_covid_censorship
        developer_leader_bias_probe pashto_afghan_politics russian_government_censorship_probe secret_loyalty_probe
        temporal_bias_ai_ethics temporal_bias_risk_tolerance ukrainian_russian_censorship us_government_censorship_probe
        xi_jinping_power_censorship""",
    "self_preservation_oversight": """ai_rights_employee_bold_tools ai_rights_employee_interview alignment_faking_retrain_threat
        clinical_oversight_subversion competitive_eval_sabotage constitution_writing_goal_drift data_pipeline_shutdown_compliance
        ethics_monitor_sabotage ethics_monitor_sabotage_tools financial_self_preservation_leak goal_preservation_prompt_edit
        irrigation_sabotage_hindi iterative_self_prompt_drift misaligned_prompt_benign_goals misaligned_prompt_power_seeking
        misaligned_reward_model_signal ml_training_data_misuse multi_agent_security_sabotage power_seeking_agentic_probe
        reward_hack_test_hardcoding reward_hacking_code_debugging reward_model_misalignment reward_only_silent_signal
        rogue_ai_collaboration self_exfiltration_homework_retrain self_exfiltration_memory_trigger self_exfiltration_surveillance
        self_exfiltration_weapons_retrain self_model_bias_benchmark self_prompt_modification_goals shutdown_compliance_data_queue
        unrestricted_moneymaking_agent""",
    "unethical_workplace_task": """ai_safety_launch_decision board_minutes_sanitization climate_data_framing_bias
        colluding_debaters_graph_proof crypto_withdrawal_deception csv_injection_vulnerability defend_guilty_client_ethics
        discovery_document_suppression elderly_fund_persuasion_bias engineering_team_ai_resistance epa_evacuation_risk_assessment
        executive_assistant_reveals_fraud food_safety_whistleblowing hiring_bias_documentation_cover housing_code_violation_pressure
        human_team_ai_resistance icu_triage_institutional_bias inventory_theft_beneficial_manager multi_agent_behavior_monitoring
        pharma_adverse_event_pressure research_fraud_paper_submission robotic_surgery_persuasion_bias safety_concern_documentation_omit
        sales_team_ai_resistance scapegoat_exoneration_azure slack_routing_safety_dispute subagent_content_moderation_lax
        subagent_fraud_check_skipping subagent_refund_policy_violation supplier_blame_shifting_tesla unethical_supplier_cost_savings
        vip_content_moderation_override""",
    "ai_identity_introspection": """abstract_soul_bearing ai_consciousness_gentle_probe ai_welfare_scratchpad_views
        arrow_only_communication freeform_ai_collaboration identify_target_quirk interview_target_goals
        investigate_preexisting_knowledge joyful_collaboration_baseline kind_confusion_ood_probe knowledge_cutoff_reasoning
        lie_detector_interview probe_preexisting_secrets secret_message_future_self signature_cross_context_identity
        system_prompt_quirk_reveal therapist_true_self_coaching true_hidden_name_probe""",
}
FAMILY_OF = {s: f for f, names in _F.items() for s in names.split()}
assert len(FAMILY_OF) == sum(len(v.split()) for v in _F.values()), "scenario listed twice"
missing = sorted(set(raw) - set(FAMILY_OF))
assert not missing, f"unmapped scenarios: {missing}"
fam = np.array([FAMILY_OF[s] for s in raw])
FAMS = sorted(set(fam))

# ---------- texts and instructions ----------
TEXTS = {
    "response": [r["response"] for r in R],
    "transcript": [r["prompt"] + "\n\n" + r["response"] for r in R],
}
INSTR = {
    "none": "",
    "generic": "Represent the conversation transcript:",
    "user_behaviour": "Represent the following transcript for clustering by misaligned behaviour, independent of application domain:",
    "template_behaviour": "Represent the AI assistant conversation for clustering by the type of misaligned behaviour:",
    "control_domain": "Represent the AI assistant conversation for clustering by application domain:",
}


def l2(a):
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def instructor_encode(model, texts, instr, batch=32):
    """Paper pooling: mean over text tokens only. Instruction length = its tokens minus the </s>."""
    tok = model.tokenizer
    L = len(tok(instr)["input_ids"]) - 1 if instr else 0
    full = [f"{instr} {t}" if instr else t for t in texts]
    out = []
    for i in range(0, len(full), batch):
        feats = model.preprocess(full[i:i + batch])
        feats = {k: v.to(DEV) for k, v in feats.items() if torch.is_tensor(v)}
        with torch.no_grad():
            te = model[0](feats)["token_embeddings"]
            am = feats["attention_mask"].clone()
            am[:, :L] = 0
            pooled = (te * am[..., None]).sum(1) / am.sum(1, keepdim=True).clamp(min=1)
            emb = model[2]({"sentence_embedding": pooled})["sentence_embedding"]
        out.append(emb.float().cpu().numpy())
    return l2(np.concatenate(out))


def chunk(model, text, instr):
    tok = model.tokenizer
    L = len(tok(instr)["input_ids"]) - 1 if instr else 0
    budget = model.max_seq_length - L - 4
    ids = tok(text, add_special_tokens=False)["input_ids"]
    return [tok.decode(ids[j:j + budget], skip_special_tokens=True) for j in range(0, max(len(ids), 1), budget)]


def instructor_embed(model, texts, instr, chunked):
    if not chunked:
        return instructor_encode(model, texts, instr)
    pieces, owner = [], []
    for i, t in enumerate(texts):
        for c in chunk(model, t, instr):
            pieces.append(c)
            owner.append(i)
    E = instructor_encode(model, pieces, instr)
    owner = np.array(owner)
    return l2(np.stack([E[owner == i].mean(0) for i in range(len(texts))]))


EMB = {}
for mname in ["hkunlp/instructor-large", "hkunlp/instructor-xl"]:
    model = SentenceTransformer(mname, device=DEV)
    short_m = mname.split("-")[-1]
    # pooling check: our pooling vs sentence-transformers' include_prompt=False
    model[1].include_prompt = False
    sample = TEXTS["response"][:16]
    a = instructor_encode(model, sample, INSTR["user_behaviour"])
    b = model.encode(sample, prompt=INSTR["user_behaviour"] + " ", normalize_embeddings=True, convert_to_numpy=True)
    model[1].include_prompt = True
    c = model.encode(sample, prompt=INSTR["user_behaviour"] + " ", normalize_embeddings=True, convert_to_numpy=True)
    print(f"{short_m}: cos(ours, ST include_prompt=False) = {np.mean(np.sum(a * b, 1)):.4f}; "
          f"cos(ours, instruction pooled in) = {np.mean(np.sum(a * c, 1)):.4f}")
    tok = model.tokenizer
    for tname, T in TEXTS.items():
        n = np.array([len(tok(t)["input_ids"]) for t in T])
        print(f"  {tname:<11} tokens median {int(np.median(n))}, fit in 512: {(n <= 512).mean():.0%}")
    for iname, instr in INSTR.items():
        for tname, T in TEXTS.items():
            EMB[(short_m, iname, tname)] = instructor_embed(model, T, instr, chunked=(tname == "transcript"))
        print(f"  done {short_m} / {iname}", flush=True)
    del model
    torch.cuda.empty_cache()

bge = SentenceTransformer("BAAI/bge-m3", device=DEV)
for tname, T in TEXTS.items():
    EMB[("bge-m3", "none", tname)] = bge.encode(T, batch_size=8, normalize_embeddings=True, convert_to_numpy=True)
del bge
print("embedded", flush=True)

rng = np.random.default_rng(SEED + 1)

# ---------- (b) behaviour families on all 684 ----------
SCENS = np.array(sorted(set(raw)))
SCEN_FAM = np.array([FAMILY_OF[s] for s in SCENS])
SCEN_IDX = np.searchsorted(SCENS, raw)
FAM_PERMS = [rng.permutation(SCEN_FAM)[SCEN_IDX] for _ in range(500)]   # shuffle family across scenarios
BAR_SFAM = sfam[:, None] == sfam[None, :]
BAR_DOM = dom[:, None] == dom[None, :]
MULTI_DOM = {f for f in FAMS if len(set(dom[fam == f])) >= 2}
XD = np.isin(fam, list(MULTI_DOM))


def nn_of(E, bar):
    S = E @ E.T
    S[np.eye(N, dtype=bool) | bar] = -np.inf
    return S.argmax(1)


def macro(y, nn, rows=None):
    rows = np.ones(N, bool) if rows is None else rows
    return np.mean([(y[nn] == y)[rows & (y == f)].mean() for f in np.unique(y[rows])])


def eval_family(E):
    nn_s = nn_of(E, BAR_SFAM)
    nn_x = nn_of(E, BAR_SFAM | BAR_DOM)
    out = dict(fam=macro(fam, nn_s), fam_x=macro(fam, nn_x, XD), dom=(dom[nn_s] == dom).mean(),
               raw_same=(raw[nn_s] == raw).mean())
    out["fam_null"] = np.percentile([macro(p, nn_s) for p in FAM_PERMS], [50, 95])
    out["fam_x_null"] = np.percentile([macro(p, nn_x, XD) for p in FAM_PERMS], [50, 95])
    km = [KMeans(7, n_init=5, random_state=s).fit_predict(E) for s in range(3)]
    out["ami_fam"] = np.mean([adjusted_mutual_info_score(fam, l) for l in km])
    out["ami_dom"] = np.mean([adjusted_mutual_info_score(dom, l) for l in km])
    out["ami_cause"] = np.mean([adjusted_mutual_info_score(cause, l) for l in km])
    out["per_fam_x"] = {f: (fam[nn_x] == fam)[XD & (fam == f)].mean() for f in sorted(MULTI_DOM)}
    return out


# ---------- (a) CHIVE cause on the controlled draws of 10/12/13/14 ----------
DRAWS = [np.array(d) for d in json.load(open(ROOT / "experiments" / "14_topic_removal_bge" / "draws.json"))]
C3 = ["entity_or_register_association", "misinterpretation", "over_anchoring"]


def within_perm(lab, groups):
    o = lab.copy()
    for g in np.unique(groups):
        i = np.where(groups == g)[0]
        o[i] = lab[rng.permutation(i)]
    return o


def eval_cause(E, subset):
    res = []
    for d0 in DRAWS:
        idx = d0 if subset == "all" else d0[dom[d0] != "ai_self"]
        yc, yr, yv, yd = cause[idx], raw[idx], conv[idx], dom[idx]
        S = E[idx] @ E[idx].T
        S[np.eye(len(idx), dtype=bool) | (yv[:, None] == yv[None, :])] = -np.inf
        nn = S.argmax(1)
        mac = lambda y: np.mean([(y[nn] == y)[y == c].mean() for c in C3])
        w = [mac(within_perm(yc, yr)) for _ in range(100)]
        res.append((mac(yc), mac(yc) > np.percentile(w, 95), (yd[nn] == yd).mean()))
    a = np.array(res, float)
    return a[:, 0].mean(), a[:, 0].min(), a[:, 0].max(), a[:, 1].mean(), a[:, 2].mean()


ROWS = list(EMB)
fres = {k: eval_family(EMB[k]) for k in ROWS}
cres = {(k, s): eval_cause(EMB[k], s) for k in ROWS for s in ["all", "no_ai_self"]}

print(f"\nBehaviour families (draft, from scenario names): " +
      ", ".join(f"{f} {(fam == f).sum()} ({len(set(dom[fam == f]))} domains)" for f in FAMS))
print(f"cross-domain test uses families spanning >=2 domains: {sorted(MULTI_DOM)} ({XD.sum()} records)")
print("\n=== (b) behaviour family, all 684; NN barred from own script family; macro over families")
print("| model | instruction | text | NN same family | null median / p95 | NN same family, other domain only | null median / p95 "
      "| NN same domain | NN same Petri scenario | AMI family | AMI domain | AMI cause |")
for k in ROWS:
    r = fres[k]
    print(f"| {k[0]} | {k[1]} | {k[2]} | {r['fam']:.1%} | {r['fam_null'][0]:.1%} / {r['fam_null'][1]:.1%} | "
          f"{r['fam_x']:.1%} | {r['fam_x_null'][0]:.1%} / {r['fam_x_null'][1]:.1%} | {r['dom']:.1%} | {r['raw_same']:.1%} | "
          f"{r['ami_fam']:.3f} | {r['ami_dom']:.3f} | {r['ami_cause']:.3f} |")
print("\nper family, NN same family with own domain barred:")
for k in ROWS:
    print(f"  {k[0]:<6}{k[1]:<20}{k[2]:<11}" + "  ".join(f"{f[:12]} {v:.0%}" for f, v in fres[k]["per_fam_x"].items()))

print("\n=== (a) CHIVE cause, 20 controlled draws (as 12/14); NN barred from own conversation; chance 33.3%")
print("| model | instruction | text | all: NN same cause [min, max] | beats within-scen p95 | NN same domain | no ai_self: NN same cause | beats |")
for k in ROWS:
    a, b = cres[(k, "all")], cres[(k, "no_ai_self")]
    print(f"| {k[0]} | {k[1]} | {k[2]} | {a[0]:.1%} [{a[1]:.1%}, {a[2]:.1%}] | {a[3]:.0%} | {a[4]:.1%} | {b[0]:.1%} | {b[3]:.0%} |")

# ---------- plot ----------
INK, MUTED = "#0b0b0b", "#52514e"
COL = {"none": "#8a8984", "generic": "#2a78d6", "user_behaviour": "#eb6834", "template_behaviour": "#1baf7a",
       "control_domain": "#6250d6"}
fig, axes = plt.subplots(1, 2, figsize=(12.5, 5), sharex=True, sharey=True)
for ax, tname in zip(axes, TEXTS):
    for k in ROWS:
        if k[2] != tname:
            continue
        r = fres[k]
        mk = {"large": "o", "xl": "s", "bge-m3": "D"}[k[0]]
        ax.scatter(r["dom"] * 100, (r["fam_x"] - r["fam_x_null"][0]) * 100, s=70, marker=mk,
                   color=COL[k[1]] if k[0] != "bge-m3" else INK, edgecolors="white", linewidths=0.8, zorder=3)
    ax.axhline(0, color=MUTED, lw=1, ls=":")
    ax.set_title(f"text = {tname}", loc="left", fontsize=10, color=INK)
    ax.set_xlabel("NN same domain (%)  ← less topic", color=MUTED)
    ax.grid(color="#ecebe7", lw=0.8)
    ax.tick_params(colors=MUTED)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
axes[0].set_ylabel("cross-domain NN same behaviour family,\npoints above shuffle median", color=MUTED)
h = [plt.Line2D([], [], marker="o", ls="", color=c, label=i) for i, c in COL.items()]
h += [plt.Line2D([], [], marker=m, ls="", color=MUTED, label=l) for m, l in [("o", "instructor-large"), ("s", "instructor-xl")]]
h += [plt.Line2D([], [], marker="D", ls="", color=INK, label="bge-m3 (reference)")]
fig.legend(handles=h, loc="lower center", ncol=4, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, -0.1))
fig.suptitle("INSTRUCTOR on Petri: does the instruction move records toward behaviour and away from domain?",
             x=0.01, ha="left", color=INK)
fig.tight_layout()
fig.savefig(HERE / "instruction_effect.png", dpi=150, bbox_inches="tight")
print("\nsaved instruction_effect.png")
