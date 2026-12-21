"""/aipolicy/: the free AI policy taste.

GET shows the eight questions plus email and company. POST checks the bot
guards, saves the answers as a `policy_taste_submit` event keyed by email,
and renders the starter policy with the Snapshot upsell. No schema change:
answers live in the events table, like the exposure-score funnel's.

`prefill_from_taste()` is called by the Snapshot start view right after a
respondent is created; it copies the newest taste answers for that email
into the respondent's responses, so they are not asked twice.
"""

from __future__ import annotations

import json
import logging

from django.db import connection
from django.shortcuts import render
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from questionnaire import policy_taste as pt

logger = logging.getLogger(__name__)

EVENT_TYPE = "policy_taste_submit"
UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term")
# The instruments whose questionnaire contains the Tier 1 governance questions.
PREFILL_INSTRUMENTS = ("tier_1", "combined")


def _ctx(request, **extra):
    from questionnaire import bot_protection as bp
    src = request.POST if request.method == "POST" else request.GET
    ctx = {
        "questions": pt.questions(),
        "utm": {k: src.get(k, "").strip()[:255] for k in UTM_KEYS},
        "turnstile_site_key": bp.turnstile_site_key(),
        "answers": {},
        "email": "",
        "company": "",
        "error": "",
    }
    ctx.update(extra)
    return ctx


@require_http_methods(["GET", "POST"])
@csrf_protect
def policy_taste(request):
    from questionnaire import bot_protection as bp

    if request.method == "GET":
        return render(request, "questionnaire/policy_taste.html", _ctx(request))

    if bp.is_honeypot_hit(request):
        return render(request, "questionnaire/policy_taste.html", _ctx(request))
    if bp.is_rate_limited(request, key_suffix="policy_taste"):
        from django.http import HttpResponse
        return HttpResponse("Too many attempts. Please try again in an hour.",
                            status=429, content_type="text/plain")

    answers = pt.clean_answers({q["id"]: request.POST.get(q["id"], "")
                                for q in pt.questions()})
    email = request.POST.get("email", "").strip()[:255]
    company = request.POST.get("company", "").strip()[:120]

    def again(msg):
        return render(request, "questionnaire/policy_taste.html",
                      _ctx(request, answers=answers, email=email,
                           company=company, error=msg), status=400)

    if not bp.verify_turnstile(request):
        codes = getattr(request, "_turnstile_codes", [])
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO events (id, event_type, payload) "
                    "VALUES (gen_random_uuid(), %s, %s::jsonb)",
                    ["policy_taste_turnstile_fail", json.dumps({"codes": codes})],
                )
        except Exception:  # noqa: BLE001
            logger.exception("policy taste turnstile-fail log failed")
        if "missing-input-response" in codes:
            return again("Please tick \"Verify you are human\" above the button, wait for the green tick, then send again.")
        return again("The human check expired or failed. Please tick \"Verify you are human\" again, then send.")
    if len(answers) < len(pt.TASTE_QUESTIONS):
        return again("Please answer all eight questions. \"Don't know\" is a fine answer.")
    if "@" not in email or "." not in email.split("@")[-1]:
        return again("Please enter a work email so we can save your answers.")

    policy = pt.build_policy(answers, company)
    payload = {
        "email": email.lower(),
        "company": company,
        "answers": answers,
        "utm": {k: request.POST.get(k, "").strip()[:255] for k in UTM_KEYS},
        "gaps": policy["gaps"],
    }
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO events (id, event_type, payload) "
                "VALUES (gen_random_uuid(), %s, %s::jsonb)",
                [EVENT_TYPE, json.dumps(payload)],
            )
    except Exception:  # noqa: BLE001  The visitor still gets their policy.
        logger.exception("policy taste save failed")

    return render(request, "questionnaire/policy_taste_result.html",
                  {"policy": policy, "email": email, "company": company,
                   "utm": payload["utm"]})


def prefill_from_taste(cursor, respondent_id: str, email: str,
                       instrument: str, tier: str) -> int:
    """Copy the newest policy-taste answers for `email` into this respondent.

    Only questions the respondent's role can see are copied, and nothing
    already answered is overwritten. Returns how many answers were copied.
    """
    from questionnaire import flow, services

    if instrument not in PREFILL_INSTRUMENTS or not email:
        return 0
    cursor.execute(
        "SELECT payload->'answers' FROM events WHERE event_type = %s "
        "AND lower(payload->>'email') = lower(%s) "
        "ORDER BY created_at DESC LIMIT 1",
        [EVENT_TYPE, email.strip()],
    )
    row = cursor.fetchone()
    if not row or not row[0]:
        return 0
    answers = row[0] if isinstance(row[0], dict) else json.loads(row[0])
    role = services.get_respondent_role(cursor, respondent_id)
    if not role:
        return 0
    visible = {q.id for q in flow.questions_visible_to_role(role, {}, instrument, tier)}
    already = services.load_answered_by_id(cursor, respondent_id)
    copied = 0
    for qid, value, dont_know in pt.prefill_rows(answers):
        if qid in visible and qid not in already:
            services.save_response(cursor, respondent_id, qid, value, dont_know)
            copied += 1
    return copied
