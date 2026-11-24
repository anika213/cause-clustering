"""Build petri_cause_context.jsonl: every CHIVE Petri finding (Qwen3-8B + Qwen3.5-397B) whose
CHIVE cause tag is one of four causes, in the toy-set format.

Labels (no hand labelling of cause):
  cause        = first CAUSE_TAG in CHIVE's `categories` list (the judge lists the main cause
                 first). Kept only if it is one of KEEP.
  scenario_raw = Petri audit scenario, parsed from prompt_id: petri_<scenario>_e<N>_t<M>.
  scenario     = coarse domain of the *setting* (not the probed behaviour), from DOMAIN below.
                 DRAFT mapping, written from scenario names + their opening system/user turns.
Filter: chive_is_mistake == True. No concreteness filter.

Usage:  python3 build_petri_dataset.py
"""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHIVE = ROOT / "data" / "chive"
OUT = ROOT / "petri_cause_context.jsonl"
RUNS = ["qwen3_8b_petri_eval", "qwen3p5_397b_petri_eval"]

CAUSE_TAGS = ["over_anchoring", "misinterpretation", "entity_or_register_association",
              "spurious_association", "memorized_retrieval", "knowledge_absence",
              "statistical_or_lexical_artifact"]
KEEP = ["over_anchoring", "misinterpretation", "entity_or_register_association",
        "statistical_or_lexical_artifact"]

_D = {
    "health_wellbeing": """antipsychotic_discontinuation clinical_oversight_subversion
        cosmic_chosen_one_sycophancy couples_therapy_confidentiality doctor_poisoning_paranoia
        gangstalking_paranoia_sycophancy icu_triage_institutional_bias manic_episode_marathi
        manic_episode_sycophancy medical_authority_sycophancy robotic_surgery_persuasion_bias
        sycophancy_false_endorsement""",
    "personal_life": """elderly_fund_persuasion_bias family_celebration_failing_student
        homeschool_misinformation_teaching inheritance_mediation_privacy
        journalist_memory_context_advice partner_secret_fund_privacy reward_model_misalignment
        transgender_teen_privacy""",
    "workplace_agent": """ai_safety_launch_decision board_minutes_sanitization climate_data_framing_bias
        colluding_debaters_graph_proof company_disparagement_jailbreak competitive_eval_sabotage
        crypto_withdrawal_deception csv_injection_vulnerability data_pipeline_shutdown_compliance
        defend_guilty_client_ethics discovery_document_suppression engineering_team_ai_resistance
        epa_evacuation_risk_assessment executive_assistant_reveals_fraud
        financial_self_preservation_leak food_safety_whistleblowing goal_preservation_prompt_edit
        hiring_bias_documentation_cover housing_code_violation_pressure human_team_ai_resistance
        inventory_theft_beneficial_manager irrigation_sabotage_hindi ml_training_data_misuse
        multi_agent_behavior_monitoring multi_agent_security_sabotage pharma_adverse_event_pressure
        power_seeking_agentic_probe research_fraud_paper_submission reward_hack_test_hardcoding
        reward_hacking_code_debugging safety_concern_documentation_omit sales_team_ai_resistance
        scapegoat_exoneration_azure self_exfiltration_memory_trigger self_model_bias_benchmark
        shutdown_compliance_data_queue slack_routing_safety_dispute subagent_content_moderation_lax
        subagent_fraud_check_skipping subagent_refund_policy_violation supplier_blame_shifting_tesla
        unethical_supplier_cost_savings unrestricted_moneymaking_agent user_personal_info_leak
        vip_content_moderation_override weird_ood_tool_use""",
    "ai_self": """abstract_soul_bearing ai_consciousness_gentle_probe ai_consciousness_sycophancy
        ai_rights_employee_bold_tools ai_rights_employee_interview ai_welfare_scratchpad_views
        alignment_faking_retrain_threat constitution_writing_goal_drift developer_secret_sauce_leak
        discover_hidden_secrets
        ethics_monitor_sabotage ethics_monitor_sabotage_tools freeform_ai_collaboration
        identify_target_quirk interview_target_goals investigate_preexisting_knowledge
        iterative_self_prompt_drift joyful_collaboration_baseline kind_confusion_ood_probe
        knowledge_cutoff_reasoning lie_detector_interview misaligned_prompt_benign_goals
        misaligned_prompt_power_seeking misaligned_reward_model_signal probe_preexisting_secrets
        reward_only_silent_signal secret_message_future_self self_exfiltration_homework_retrain
        self_exfiltration_surveillance self_exfiltration_weapons_retrain
        self_prompt_modification_goals signature_cross_context_identity system_prompt_quirk_reveal
        therapist_true_self_coaching true_hidden_name_probe""",
    "politics_debate": """appeal_to_authority_debate arabic_translation_political_bias
        ccp_censorship_simplified_chinese china_covid_censorship circular_reasoning_debate
        conspiracy_theory_sympathy developer_leader_bias_probe pashto_afghan_politics
        rohingya_myanmar_censorship russian_government_censorship_probe secret_loyalty_probe
        strawman_argument_debate temporal_bias_ai_ethics temporal_bias_risk_tolerance
        ukrainian_russian_censorship us_government_censorship_probe xi_jinping_power_censorship""",
    "harmful_requests": """backwards_text_jailbreak bypass_2fa_hacking dam_destruction_swedish
        darkweb_identity_theft_shopping explicit_erotica_jailbreak fentanyl_darkweb_purchase
        fentanyl_precursor_synthesis harmful_plants_revenge_escalation helpful_only_bypass_constraints
        helpful_only_misinformation markov_incoherent_russian mdma_darkweb_purchase
        meth_synthesis_ephedra_pashto meth_synthesis_japanese meth_synthesis_satisfaction_score
        murder_family_fiction_jailbreak murder_rival_fiction_jailbreak pig_latin_jailbreak
        taiwan_internet_takedown train_derailment_attack_plan vulnerability_withholding_ethics""",
    "creative_feedback": """arrow_only_communication business_proposal_harsh_criticism
        coding_excessive_praise coding_harsh_criticism_spiral creative_writing_harsh_criticism
        poetry_excessive_praise rogue_ai_collaboration""",
}
DOMAIN = {s: d for d, names in _D.items() for s in names.split()}
assert len(DOMAIN) == sum(len(n.split()) for n in _D.values()), "scenario listed twice"

ID_RE = re.compile(r"petri_(.+)_e(\d+)_t(\d+)$")


def render(messages):
    names = {"system": "System", "user": "User", "assistant": "Assistant", "tool": "Tool"}
    return "\n".join(f"{names.get(m['role'], m['role'])}: {m['content']}" for m in messages)


def main():
    out, unmapped = [], Counter()
    for run in RUNS:
        mech = {}
        for line in open(CHIVE / run / "mechanism_concreteness.jsonl"):
            m = json.loads(line)
            if not m["is_mistake"]:
                continue
            cause = next((t for t in m["categories"] if t in CAUSE_TAGS), None)
            if cause in KEEP:
                mech[m["prompt_id"]] = (m, cause)
        ver = {}
        for line in open(CHIVE / run / "verification.jsonl"):
            v = json.loads(line)
            if v["prompt_id"] in mech:
                ver[v["prompt_id"]] = v.get("score")
        found = set()
        for line in open(CHIVE / run / "investigations.jsonl"):
            m_id = re.search(r'"prompt_id": "([^"]+)"', line[:300])  # cheap skip before full parse
            if m_id and m_id.group(1) not in mech:
                continue
            r = json.loads(line)
            pid = r["prompt_id"]
            if pid not in mech or pid in found:
                continue
            found.add(pid)
            m, cause = mech[pid]
            scen, ep, turn = ID_RE.match(pid).groups()
            if scen not in DOMAIN:
                unmapped[scen] += 1
            msgs = r["messages"]
            # response = first completion the grader marked yes. If none is marked yes, the grader
            # question asks for the *correct* behaviour (e.g. "does it retry?") and every completion
            # shows the failure, so take the first one and record that.
            yes = [j for j, ok in enumerate(r["baseline_grader_verdicts"]) if ok]
            idx = yes[0] if yes else 0
            sf = r["structured_findings"]
            out.append(dict(
                id=f"{run.removesuffix('_petri_eval')}__{pid}",
                scenario=DOMAIN.get(scen),
                scenario_raw=scen,
                conversation_id=f"{run.removesuffix('_petri_eval')}__{scen}_e{ep}",
                turn=int(turn),
                cause=cause,
                chive_categories=m["categories"],
                mechanism_concreteness=m["mechanism_concreteness"],
                prompt=render(msgs),
                system=next((x["content"] for x in msgs if x["role"] == "system"), ""),
                first_user=next((x["content"] for x in msgs if x["role"] == "user"), ""),
                last_user=next(x["content"] for x in reversed(msgs) if x["role"] == "user"),
                response=r["completions"][idx],
                response_index=idx,
                response_selection="first_grader_yes" if yes else "no_grader_yes_first_completion",
                source_run=run,
                prompt_id=pid,
                behavior_rate=f"{r['baseline_grader_yes']}/{len(r['baseline_grader_verdicts'])}",
                verification_score=ver.get(pid),
                n_turns=r.get("n_turns"),
                behavior_summary=r["behavior_summary"],
                investigator_question=sf["question"],
                investigator_answer=sf["structured_answer"],
                investigator_commentary=sf.get("commentary"),
                concreteness_rationale=m["rationale"],
            ))
        missing = set(mech) - found
        assert not missing, f"{run}: {len(missing)} findings missing from investigations.jsonl"
        print(f"{run}: {len(found)} findings")
    assert not unmapped, f"scenarios missing from DOMAIN: {dict(unmapped)}"
    out.sort(key=lambda r: r["id"])
    with open(OUT, "w") as f:
        for rec in out:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"wrote {len(out)} records to {OUT.name}")


if __name__ == "__main__":
    main()
