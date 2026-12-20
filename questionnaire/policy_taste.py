"""Free AI policy taste: eight AI Audit Snapshot questions, one starter policy.

A visitor answers eight questions that already exist in the Tier 1 bank and
gets back a short starter Standing AI Adoption Policy(TM): one clause per
answer, each marked "in place" or "gap". The questions are read from the
bank by ID, so their wording and options stay identical to the paid
Snapshot. That is what lets the answers be carried into a later Snapshot
purchase without the buyer answering twice.

The first six are the report's own POLICY_FIELDS (reports/report_render.py);
the last two add the two rules a policy most often needs on day one: what
data may go into AI tools, and human review of what comes out.

Clause text is deterministic: no model call, so the free page costs nothing
to run and the same answers always produce the same policy.
"""

from __future__ import annotations

from questionnaire.question_bank import TIER_1_QUESTIONS

DONT_KNOW = "Don't know"

# (question_id, policy heading). Order is the order on the page and in the policy.
TASTE_QUESTIONS = [
    ("T1-B-004", "Accountable owner"),
    ("T1-F-001", "Published AI usage policy"),
    ("T1-B-024", "Approval before adoption"),
    ("T1-E-001", "Data that may not go into AI tools"),
    ("T1-E-011", "Human review of AI output"),
    ("T1-C-006", "AI budget"),
    ("T1-F-021", "Recurring review"),
    ("T1-B-023", "Exit criteria"),
]

# Short, plain wording for the page. The bank's own text is kept for storage.
PROMPT_OVERRIDES = {
    "T1-B-004": "Who owns your company's list of AI tools?",
}

IN_PLACE, PARTIAL, GAP = "in place", "partial", "gap"

# question_id -> {option: (status, clause)}. "{co}" is the company name.
CLAUSES = {
    "T1-B-004": {
        "Named individual": (IN_PLACE,
            "{co} names one AI Owner, who keeps the list of approved AI tools and answers for how they are used."),
        "Committee or team": (PARTIAL,
            "An AI committee oversees the use of AI at {co}. One named member chairs it and is accountable for its decisions."),
        "External consultant": (PARTIAL,
            "An employee of {co} is the AI Owner. Outside advisers support the AI Owner but do not replace them."),
        "No clear owner": (GAP,
            "{co} will name one AI Owner within 30 days. Until then, the chief executive is the AI Owner."),
        DONT_KNOW: (GAP,
            "{co} will name one AI Owner within 30 days. Until then, the chief executive is the AI Owner."),
    },
    "T1-F-001": {
        "Yes — current and trained": (IN_PLACE,
            "Every employee reads this policy and completes AI-use training when they join and every year after."),
        "Yes — written but not trained": (PARTIAL,
            "This policy is published, and every employee completes AI-use training on it within 60 days and every year after."),
        "Drafted but not published": (GAP,
            "This policy is published to all employees within 30 days, and every employee confirms they have read it."),
        "No": (GAP,
            "This policy is published to all employees within 30 days, and every employee confirms they have read it."),
        DONT_KNOW: (GAP,
            "This policy is published to all employees within 30 days, and every employee confirms they have read it."),
    },
    "T1-B-024": {
        "Yes — required and consistently followed": (IN_PLACE,
            "No AI tool is used for company work until the AI Owner approves it and adds it to the approved list."),
        "Yes — exists but inconsistent": (PARTIAL,
            "No AI tool is used for company work until the AI Owner approves it. Tools already in use without approval are reviewed within 60 days."),
        "No": (GAP,
            "From the date of this policy, no new AI tool is used for company work until the AI Owner approves it and adds it to the approved list."),
        DONT_KNOW: (GAP,
            "From the date of this policy, no new AI tool is used for company work until the AI Owner approves it and adds it to the approved list."),
    },
    "T1-E-001": {
        "Yes — known": (GAP,
            "No one enters confidential, customer, personal or regulated data into an AI tool that is not on the approved list. The known cases are reviewed by the AI Owner within 14 days."),
        "Suspected": (GAP,
            "No one enters confidential, customer, personal or regulated data into an AI tool that is not on the approved list. The AI Owner checks the suspected cases within 30 days."),
        "No": (IN_PLACE,
            "No one enters confidential, customer, personal or regulated data into an AI tool that is not on the approved list."),
        DONT_KNOW: (GAP,
            "No one enters confidential, customer, personal or regulated data into an AI tool that is not on the approved list. The AI Owner finds out within 30 days whether this has happened."),
    },
    "T1-E-011": {
        "Yes — routinely": (GAP,
            "A person reviews and approves anything AI writes before it reaches a customer. This applies from the date of this policy."),
        "Sometimes": (PARTIAL,
            "A person reviews and approves anything AI writes before it reaches a customer, with no exceptions."),
        "No": (IN_PLACE,
            "A person reviews and approves anything AI writes before it reaches a customer."),
        DONT_KNOW: (GAP,
            "A person reviews and approves anything AI writes before it reaches a customer. Each team lead confirms this to the AI Owner within 30 days."),
    },
    "T1-C-006": {
        "Yes — at company level": (IN_PLACE,
            "AI spend is a separate line in the company budget, and the AI Owner reports it against budget every quarter."),
        "Yes — at department level": (PARTIAL,
            "AI spend is a separate line in each department's budget and is rolled up into one company total every quarter."),
        "Partial": (PARTIAL,
            "All AI spend, including subscriptions bought on expense cards, is recorded as a separate budget line within 90 days."),
        "No": (GAP,
            "AI spend becomes a separate budget line within 90 days, so the company can see what it spends on AI in one number."),
        DONT_KNOW: (GAP,
            "AI spend becomes a separate budget line within 90 days, so the company can see what it spends on AI in one number."),
    },
    "T1-F-021": {
        "Yes — all three cadences": (IN_PLACE,
            "The AI Owner reviews AI use monthly, management reviews it quarterly and the board reviews it yearly, with written minutes each time."),
        "Some cadences": (PARTIAL,
            "AI use is reviewed monthly by the AI Owner, quarterly by management and yearly by the board, with written minutes each time."),
        "No": (GAP,
            "Starting next quarter, management reviews AI use, spend and incidents every quarter and keeps written minutes."),
        DONT_KNOW: (GAP,
            "Starting next quarter, management reviews AI use, spend and incidents every quarter and keeps written minutes."),
    },
    "T1-B-023": {
        "Yes — value": (IN_PLACE,
            "Every approved AI tool has a stated goal. A tool that misses its goal for two quarters is retired."),
        "Yes — risk/compliance": (PARTIAL,
            "A tool that raises a risk or compliance concern is retired. Every approved tool also has a stated goal, and a tool that misses it for two quarters is retired."),
        "Yes — both": (IN_PLACE,
            "A tool is retired if it misses its stated goal for two quarters or raises a risk or compliance concern the AI Owner cannot resolve."),
        "No tools retired": (GAP,
            "Every approved AI tool gets a stated goal at approval. A tool that misses it for two quarters is retired."),
        DONT_KNOW: (GAP,
            "Every approved AI tool gets a stated goal at approval. A tool that misses it for two quarters is retired."),
    },
}


def _bank():
    return {q["id"]: q for q in TIER_1_QUESTIONS}


def questions() -> list[dict]:
    """The eight questions as the page shows them, in order."""
    bank = _bank()
    out = []
    for qid, heading in TASTE_QUESTIONS:
        q = bank[qid]
        out.append({
            "id": qid,
            "heading": heading,
            "prompt": PROMPT_OVERRIDES.get(qid, q["question_text"]),
            "options": list(q["options"]),
        })
    return out


def clean_answers(raw) -> dict[str, str]:
    """Keep only answers that are a real option of a taste question."""
    if not isinstance(raw, dict):
        return {}
    allowed = {q["id"]: set(q["options"]) for q in questions()}
    return {qid: str(raw[qid]) for qid in allowed
            if isinstance(raw.get(qid), str) and raw[qid] in allowed[qid]}


def build_policy(answers: dict[str, str], company: str = "") -> dict:
    """Turn answers into the starter policy. Unanswered questions are gaps."""
    co = (company or "").strip()[:120] or "The company"
    sections = []
    for n, (qid, heading) in enumerate(TASTE_QUESTIONS, start=1):
        ans = answers.get(qid) or DONT_KNOW
        status, clause = CLAUSES[qid].get(ans, CLAUSES[qid][DONT_KNOW])
        clause = clause.replace("{co}", co)
        # "The company" opens a sentence; mid-sentence it reads "the company".
        if co == "The company":
            clause = clause[0] + clause[1:].replace("The company", "the company")
        sections.append({"n": n, "heading": heading, "answer": ans,
                         "status": status, "clause": clause})
    gaps = sum(1 for s in sections if s["status"] == GAP)
    partial = sum(1 for s in sections if s["status"] == PARTIAL)
    return {
        "title": f"{co if co != 'The company' else 'Your company'}: Standing AI Adoption Policy\u2122 (starter excerpt)",
        "sections": sections,
        "gaps": gaps,
        "partial": partial,
        "in_place": len(sections) - gaps - partial,
    }


def prefill_rows(answers: dict[str, str]) -> list[tuple[str, dict, bool]]:
    """(question_id, answer_value, is_dont_know) in the shape save_response takes."""
    return [(qid, {"selected": ans}, ans == DONT_KNOW)
            for qid, ans in clean_answers(answers).items()]
