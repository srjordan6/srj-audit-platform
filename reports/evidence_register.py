"""AI Evidence Register appendix for the AI Audit Snapshot report.

The 20 rows are the theworldofai.org AI Evidence Register (download slug
`ai-evidence-register`, srj_audit.twoai_downloads), each mapped to
ISO/IEC 42001 and the NIST AI RMF. The report pre-fills each row's status
from the engagement's own Snapshot answers:

    In place  the answer says the artefact exists and is maintained
    Draft     it exists in part, informally, or is not followed consistently
    Missing   it does not exist, or the respondent does not know
    Not assessed  no respondent answered a question that bears on it

Each row lists the questions that bear on it, strongest first. The first
one answered decides; "Don't know" counts as Missing, because evidence
nobody can locate cannot be produced. An option starting "N/A" moves on to
the next question, and to Not applicable when none is left.

The Snapshot asks about practices, not about each artefact, so several
rows are inferred from the nearest question. The `basis` shown on every
row names the question used, so a reader can see what the status rests on.
"""

from __future__ import annotations

IN_PLACE, DRAFT, MISSING = "In place", "Draft", "Missing"
NOT_ASSESSED, NOT_APPLICABLE = "Not assessed", "Not applicable"

# Section, rows. Row: (id, evidence, iso, nist, eu_ai_act, [(qid, {option prefix: status})]).
# Option keys are prefixes of the bank's option text, matched case-sensitively.
REGISTER = [
    ("A. Programme evidence", [
        ("E1", "AI management system scope statement", "Clause 4.3", "Govern 1", "Art. 17", [
            ("T1-F-013", {"Yes — formal": IN_PLACE, "Yes — informal": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E2", "AI policy, signed by top management", "Clause 5.2, A.2", "Govern 1", "Art. 17", [
            ("T1-F-001", {"Yes — current": IN_PLACE, "Yes — written": IN_PLACE, "Drafted": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E3", "Roles and responsibilities, with a named accountable executive", "Clause 5.3, A.3", "Govern 2", "Art. 17, 26(2)", [
            ("T1-B-004", {"Named individual": IN_PLACE, "Committee": DRAFT, "External consultant": DRAFT, "No clear owner": MISSING, "Don't know": MISSING}),
        ]),
        ("E4", "AI objectives and the plan to reach them", "Clause 6.2", "Govern 1", "—", [
            ("T1-D-007", {"No targets exist": MISSING, "No": IN_PLACE, "Yes": DRAFT, "Don't know": MISSING}),
        ]),
        ("E5", "AI system inventory, reconciled to systems actually running", "Clause 8.1, A.4", "Map 1", "Art. 6, 49", [
            ("T1-B-001", {"Yes — comprehensive": IN_PLACE, "Yes — partial": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E6", "Training and competence records for people who build, run or review AI", "Clause 7.2", "Govern 2", "Art. 4, 26(2)", [
            ("T1-F-011", {"Yes — required": IN_PLACE, "Yes — optional": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
    ]),
    ("B. Risk and impact evidence", [
        ("E7", "AI risk assessment method and risk criteria", "Clause 6.1.2", "Map 4, Measure 1", "Art. 9", [
            ("T1-F-026", {"Yes — V1": IN_PLACE, "Yes — taxonomy": DRAFT, "Yes — informal": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-F-010", {"Yes — with named owners": IN_PLACE, "Yes — with owners and": IN_PLACE, "Yes — with owners only": DRAFT, "Yes — listed": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E8", "Risk assessment for each in-scope AI system", "Clause 8.2", "Map 5, Measure 2", "Art. 9", [
            ("T1-F-020", {"Yes": IN_PLACE, "Partial": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-F-019", {"Yes": DRAFT, "Some": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E9", "Risk treatment plan and Statement of Applicability for Annex A controls", "Clause 6.1.3, 8.3", "Manage 1", "Art. 9", [
            ("T1-F-010", {"Yes — with named owners": IN_PLACE, "Yes — with owners and": IN_PLACE, "Yes — with owners only": DRAFT, "Yes — listed": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E10", "AI system impact assessment for each system that affects people", "Clause 6.1.4, 8.4, A.5", "Map 3, Map 5", "Art. 27", [
            ("T1-F-019", {"Yes": IN_PLACE, "Some": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-D-019", {"Yes": IN_PLACE, "No — but planned": DRAFT, "No": MISSING, "N/A": None, "Don't know": MISSING}),
        ]),
    ]),
    ("C. Lifecycle and operation evidence", [
        ("E11", "Data quality and provenance records for training and input data", "A.7", "Map 2, Measure 2", "Art. 10", [
            ("T1-F-023", {"Yes — for all": IN_PLACE, "Yes — for some": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-E-006", {"Yes": IN_PLACE, "Partial": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E12", "Pre-deployment test report with pass thresholds", "A.6", "Measure 2", "Art. 9, 15", [
            ("T1-F-022", {"Yes — comprehensive": IN_PLACE, "Yes — partial": DRAFT, "No — but in progress": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-D-015", {"Yes": DRAFT, "Yes — formal": DRAFT, "Yes — informal": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E13", "Approval to deploy, naming the decider and any conditions", "A.6", "Manage 1", "Art. 16, 43", [
            ("T1-B-024", {"Yes — required": IN_PLACE, "Yes — exists": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-F-007", {"Yes — required": IN_PLACE, "Yes — recommended": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E14", "Information given to users and affected people about the AI", "A.8", "Govern 4, Map 1", "Art. 13, 26(11), 50", [
            ("T1-E-015", {"Yes — disclosed": IN_PLACE, "Yes — not disclosed": MISSING, "No": None, "Don't know": MISSING}),
            ("T1-E-005", {"Yes": IN_PLACE, "No": MISSING, "N/A": None, "Don't know": MISSING}),
        ]),
        ("E15", "Vendor due diligence and contract terms for third-party AI", "A.10", "Govern 6", "Art. 25", [
            ("T1-E-032", {"Yes — standard": IN_PLACE, "Yes — AI-specific": DRAFT, "Yes — generic": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-E-018", {"Yes": IN_PLACE, "Some": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-E-003", {"Yes": IN_PLACE, "Some": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E16", "Monitoring log for drift, errors and complaints", "Clause 9.1", "Measure 3, Manage 4", "Art. 26(5), 72", [
            ("T1-D-005", {"Executive team": IN_PLACE, "Functional leaders": IN_PLACE, "Individual tool owners": DRAFT, "No one": MISSING, "Don't know": MISSING}),
            ("T1-D-011", {"Yes — documented": IN_PLACE, "Yes — informal": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E17", "Incident register and corrective actions", "Clause 10.2", "Manage 4", "Art. 73", [
            ("T1-F-029", {"Yes — register maintained with": IN_PLACE, "Yes — register maintained but": DRAFT, "Yes — ad-hoc": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-F-008", {"Yes — tested": IN_PLACE, "Yes — written": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
    ]),
    ("D. Assurance evidence", [
        ("E18", "Internal audit programme and the latest audit report", "Clause 9.2", "Govern 1", "Art. 17", [
            ("T1-F-027", {"Yes — maintained per": IN_PLACE, "Yes — maintained but": DRAFT, "Yes — informal": DRAFT, "No": MISSING, "N/A": None, "Don't know": MISSING}),
            ("T1-F-009", {"Yes": IN_PLACE, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E19", "Management review minutes, with decisions and actions", "Clause 9.3", "Govern 1", "—", [
            ("T1-F-028", {"Yes — documented": IN_PLACE, "Yes — minutes": DRAFT, "Yes — informal": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-F-021", {"Yes": IN_PLACE, "Some": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E20", "Continual improvement log", "Clause 10.1", "Manage 4", "Art. 72", [
            ("T1-F-006", {"Yes": DRAFT, "Yes — multiple": IN_PLACE, "Yes — at least one": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
    ]),
    ("E. Law-specific evidence", [
        ("E21", "EU AI Act risk-tier classification for each AI system with EU exposure", "A.5", "Map 1", "Art. 5, 6, Annex III", [
            ("T1-F-015", {"Yes — classified, documented": IN_PLACE, "Yes — classified informally": DRAFT, "No": MISSING, "N/A": None, "Don't know": MISSING}),
        ]),
        ("E22", "Provider or deployer role recorded for each system under the EU AI Act", "Clause 4.1", "Govern 6", "Art. 3, 16, 25, 26", [
            ("T1-F-016", {"Yes — for all": IN_PLACE, "Yes — for some": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E23", "Map of AI systems to sector rules (HIPAA, GLBA, FERPA, DFARS, EU AI Act high-risk, NYC LL144)", "Clause 4.2", "Govern 1, Map 1", "Art. 6", [
            ("T1-F-024", {"Yes — current": IN_PLACE, "Yes — could compile": DRAFT, "No": MISSING, "N/A": None, "Don't know": MISSING}),
        ]),
        ("E24", "Independent bias audit for AI used in hiring (NYC Local Law 144) and its published summary", "A.5", "Measure 2", "Art. 10(2)(f)", [
            ("T1-E-024", {"Yes — current": IN_PLACE, "Yes — in progress": DRAFT, "No": MISSING, "Don't know": MISSING}),
            ("T1-E-023", {"Yes — by independent": IN_PLACE, "Yes — internally": DRAFT, "No": MISSING, "Don't know": MISSING}),
        ]),
        ("E25", "Human oversight and override design for AI affecting fundamental rights (GDPR Art. 22)", "A.9", "Govern 3, Manage 2", "Art. 14, 26(2)", [
            ("T1-E-033", {"Yes — for every": IN_PLACE, "Yes — designed in but": DRAFT, "Yes — for some": DRAFT, "No": MISSING, "N/A": None, "Don't know": MISSING}),
        ]),
        ("E26", "Regulator incident notification procedure (GDPR Art. 33, NYDFS Part 500, DORA, NIS2)", "Clause 10.2", "Manage 4", "Art. 73", [
            ("T1-F-025", {"Confident — documented and tested": IN_PLACE, "Confident — documented only": DRAFT, "Likely": DRAFT, "No": MISSING, "N/A": None, "Don't know": MISSING}),
        ]),
    ]),
]

ALL_QIDS = sorted({qid for _, rows in REGISTER for *_, rules in rows for qid, _ in rules})


def _selected(resp):
    """The single option a response picked, or None for no usable answer."""
    if not resp:
        return None
    if resp.get("dont_know"):
        return "Don't know"
    value = resp.get("value")
    if isinstance(value, dict):
        if value.get("_placeholder"):
            return None
        sel = value.get("selected")
        if isinstance(sel, list):
            sel = sel[0] if sel else None
        return str(sel) if sel else None
    return str(value) if value else None


def _status_for(answer: str, rule: dict):
    """Status for an answer under one rule. Longest matching prefix wins, so
    "No — but planned" is not read as "No". Returns (matched, status)."""
    best = None
    for prefix, status in rule.items():
        if answer.startswith(prefix) and (best is None or len(prefix) > len(best[0])):
            best = (prefix, status)
    if best is None:
        return False, None
    return True, best[1]


def build_register(responses: dict, question_text: dict | None = None) -> dict:
    """`responses` is report_render's {qid: {"value", "dont_know"}}.

    Returns {"sections": [{"title", "rows": [...]}], "counts": {status: n}}.
    """
    question_text = question_text or {}
    sections, counts = [], {}
    for title, rows in REGISTER:
        out_rows = []
        for rid, evidence, iso, nist, eu, rules in rows:
            status, basis = NOT_ASSESSED, ""
            skipped_na = False
            for qid, rule in rules:
                answer = _selected(responses.get(qid))
                if answer is None:
                    continue
                matched, st = _status_for(answer, rule)
                if not matched:
                    continue
                if st is None:  # N/A-type answer: try the next question
                    skipped_na = True
                    continue
                status = st
                basis = f"{qid}: {answer}"
                break
            if status == NOT_ASSESSED and skipped_na:
                status = NOT_APPLICABLE
            out_rows.append({"id": rid, "evidence": evidence, "iso": iso,
                             "nist": nist, "eu": eu, "status": status, "basis": basis,
                             "basis_question": question_text.get(basis.split(":")[0], "") if basis else ""})
            counts[status] = counts.get(status, 0) + 1
        sections.append({"title": title, "rows": out_rows})
    return {"sections": sections, "counts": counts}
