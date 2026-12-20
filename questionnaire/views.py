"""HTTP layer for questionnaire flow.

Sprint D PR 5: lifecycle-aware rendering. State-based dispatch:
- Locked  -> _locked.html
- Expired -> _expired.html
- Editable -> include countdown_text in context
- Draft   -> standard question rendering
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from django.db import connection, transaction
from django.http import HttpResponseBadRequest, HttpResponseNotFound
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from engagements import lifecycle
from questionnaire import services, session as session_module
from questionnaire.attestation import CURRENT_TIER_1_ATTESTATION
from questionnaire.decorators import require_writable_state
from questionnaire.resume_email import send_resume_email_async


COMPLETE_TEMPLATE = "questionnaire/partials/_questionnaire_complete.html"
COMPLETE_SHELL_TEMPLATE = "questionnaire/complete_shell.html"
LOCKED_TEMPLATE = "questionnaire/partials/_locked.html"
EXPIRED_TEMPLATE = "questionnaire/partials/_expired.html"


def _maybe_deliver_part(cursor, rid: str, question_id: str) -> None:
    """OD-19: on a combined engagement the governance questions come first.
    The moment the last Pillar I question this respondent sees is answered,
    the governance report is delivered; the security report follows when
    the security questions are done. Only Pillar I ids can finish the
    governance part, so other saves cost nothing here."""
    if not str(question_id).startswith("T1-"):
        return
    if services.get_respondent_instrument(cursor, rid) != "combined":
        return
    if services.part_complete(cursor, rid, "tier_1"):
        from reports.auto_delivery import on_part_complete
        on_part_complete(cursor, rid, "tier_1")


def _resolve_respondent_id(request) -> str | None:
    # Identity comes ONLY from the session (set by start / signed resume
    # token / aiscore). Never trust a respondent_id query parameter --
    # accepting one lets anyone read or edit another respondent (IDOR).
    return request.session.get("respondent_id")


def _normalize_progress(progress):
    """Coerce progress into {current, total, percent} with safe ints."""
    if not progress:
        return {}
    if isinstance(progress, tuple):
        if len(progress) < 2:
            return {}
        current = int(progress[0] or 0)
        total = int(progress[1] or 0)
    elif isinstance(progress, dict):
        current = int(progress.get("current") or 0)
        total = int(progress.get("total") or 0)
        if "percent" in progress and progress["percent"] is not None:
            percent = int(progress["percent"])
            return {"current": current, "total": total, "percent": percent}
    else:
        return {}
    percent = int(round((current / total) * 100)) if total else 0
    return {"current": current, "total": total, "percent": percent}


def _parse_matrix_grid_from_post(post):
    """Grid pattern: row_name_<i> + cell_<row>_<col>=<option>."""
    rows = {}
    for key in post.keys():
        if key.startswith("row_name_"):
            idx = key[len("row_name_"):]
            rows.setdefault(idx, {})["name"] = (post.get(key) or "").strip()
        elif key.startswith("cell_"):
            parts = key.split("_")
            if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
                _, row_idx, col_idx = parts
                rows.setdefault(row_idx, {}).setdefault("cells", {})[col_idx] = post.get(key)
    if not rows:
        return None
    return {"matrix_type": "grid", "rows": rows}


def _parse_matrix_choice_from_post(post):
    """Choice pattern: row_<i>=<selected column label>."""
    rows = {}
    for key in post.keys():
        if key.startswith("row_") and not key.startswith("row_name_"):
            idx = key[len("row_"):]
            if idx.isdigit():
                rows[idx] = post.get(key)
    if not rows:
        return None
    return {"matrix_type": "choice", "rows": rows}


def _dispatch_by_state(request, cursor, respondent_id: str):
    """Render Locked/Expired/complete/next-question based on lifecycle state."""
    lifecycle_ctx = services.get_lifecycle_context(cursor, respondent_id)
    if lifecycle_ctx is None:
        return HttpResponseNotFound("respondent not found")

    state = lifecycle_ctx["state"]
    if state == lifecycle.LOCKED:
        return render(request, LOCKED_TEMPLATE, {})
    if state == lifecycle.EXPIRED:
        return render(request, EXPIRED_TEMPLATE, {})

    ctx = services.get_next_question_context(cursor, respondent_id)
    if ctx is None:
        is_htmx = request.headers.get("HX-Request") == "true"
        template = COMPLETE_TEMPLATE
        if not is_htmx and request.method == "GET":
            template = COMPLETE_SHELL_TEMPLATE
        # Pass payment_status so the completion template can skip the
        # paywall for comped / paid engagements and instead confirm the
        # report is being generated + emailed.
        try:
            cursor.execute(
                "SELECT e.payment_status FROM engagements e "
                "JOIN respondents r ON r.engagement_id = e.id "
                "WHERE r.id = %s LIMIT 1",
                (respondent_id,),
            )
            row = cursor.fetchone()
            payment_status = row[0] if row else "free"
        except Exception:  # noqa: BLE001
            payment_status = "free"
        return render(request, template, {"payment_status": payment_status})

    # Track cursor position so the Previous / Forward buttons know where
    # the user just was without depending on client-side JS.
    request.session["current_question_id"] = ctx["question"].id
    request.session.modified = True  # force write; Django sometimes skips

    countdown_text = None
    if state == lifecycle.EDITABLE:
        countdown_text = lifecycle.format_countdown(
            lifecycle_ctx["window_end_ts"],
            datetime.now(timezone.utc),
        )

    progress = _normalize_progress(ctx.get("progress"))

    template = ctx["partial"]
    is_htmx = request.headers.get("HX-Request") == "true"
    if not is_htmx and request.method == "GET":
        template = "questionnaire/question_shell.html"
    return render(
        request,
        template,
        {
            "question": ctx["question"],
            "progress": progress,
            "countdown_text": countdown_text,
            "submit_url": "/q/submit/",
            "initial_question_template": ctx["partial"],
        },
    )


def _render_ctx(request, ctx):
    """Shared render helper for Previous / Forward views.

    Also updates session["current_question_id"] so subsequent Previous /
    Forward / Save clicks know where the user just was.
    """
    request.session["current_question_id"] = ctx["question"].id
    request.session.modified = True  # force write; Django sometimes skips
    progress = _normalize_progress(ctx.get("progress"))
    template = ctx["partial"]
    is_htmx = request.headers.get("HX-Request") == "true"
    if not is_htmx and request.method == "GET":
        template = "questionnaire/question_shell.html"
    return render(
        request,
        template,
        {
            "question": ctx["question"],
            "prior_answer": ctx.get("prior_answer"),
            "progress": progress,
            "submit_url": "/q/submit/",
            "initial_question_template": ctx["partial"],
        },
    )


def _current_qid_from_session_or_query(request):
    return (
        request.session.get("current_question_id")
        or request.GET.get("current_question_id")
        or request.headers.get("X-Current-Question-Id")
        or ""
    ).strip() or None


@require_http_methods(["GET"])
def forward_question(request):
    """Render the visible question immediately AFTER the user's current
    position (tracked in session). Prefills prior_answer if the target
    question was already answered. Distinct from /q/next/ which is the
    auto-advance flow controller."""
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")
    current_qid = _current_qid_from_session_or_query(request)
    with connection.cursor() as cursor:
        ctx = services.get_next_visible_question_context_by_position(
            cursor, rid, current_qid
        )
    if ctx is None:
        return HttpResponseNotFound("no next question")
    return _render_ctx(request, ctx)


@require_http_methods(["POST"])
@csrf_protect
def regenerate_report_view(request):
    """Explicit user-triggered regeneration from /q/review/.

    User batches multiple edits, then clicks "Regenerate report" to
    trigger a single new PDF + Postmark send. AI narrative is reused
    from the ai_analysis_v2 events cache (no new Claude call).
    """
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")
    with connection.cursor() as cursor:
        try:
            from reports.auto_delivery import regenerate_after_edit
            regenerate_after_edit(cursor, rid)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).exception(
                "manual regenerate failed for %s", rid
            )
    return redirect("questionnaire:review")


@require_http_methods(["POST"])
@csrf_protect
def ai_recommend_laws_view(request):
    """Trigger a Claude Sonnet call to recommend AI-relevant laws.

    Uses the company profile we already know (industry, size, geographic
    footprint, revenue) + the 59-law catalog. Returns the LAW_INVENTORY
    partial re-rendered with recommendations overridden by the AI result.
    Cached in events.law_ai_recommendation so re-clicks return instantly.
    """
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")

    force = request.POST.get("force") == "1"
    with connection.cursor() as cursor:
        rctx = services._load_respondent_context(cursor, rid)
        answered = services.load_answered_by_id(cursor, rid)
        # Assemble the profile we send to Claude. Include revenue if the
        # respondent has already answered T1-A-007; otherwise omit it.
        # Prefer signup-captured company profile (industry / size /
        # revenue / geographic). Fall back to T1-A-005 and T1-A-007 for
        # any engagement created before those moved to signup.
        legacy_geo = (
            (answered.get("T1-A-005") or {}).get("selected")
            if isinstance(answered.get("T1-A-005"), dict) else None
        )
        legacy_rev = (
            (answered.get("T1-A-007") or {}).get("selected")
            if isinstance(answered.get("T1-A-007"), dict) else None
        )
        profile = {
            "industry": rctx.get("company_industry"),
            "size_bracket": rctx.get("company_size_bracket"),
            "role_of_respondent": rctx.get("respondent_role"),
            "geographic_footprint": rctx.get("geographic_footprint") or legacy_geo,
            "annual_revenue": rctx.get("annual_revenue") or legacy_rev,
            "regulations_the_user_already_checked": (
                (answered.get("T1-A-006") or {}).get("selected")
                if isinstance(answered.get("T1-A-006"), dict) else None
            ),
        }

        from questionnaire.law_ai_recommender import ai_recommend_laws
        ai_result = ai_recommend_laws(rid, profile, force_refresh=force)

        # Re-render the T1-A-006 partial with AI recommendations layered on top.
        # Find the T1-A-006 question object.
        from questionnaire import flow
        role = services.get_respondent_role(cursor, rid)
        visible = flow.questions_visible_to_role(role, answered, "tier_1")
        q_target = next((q for q in visible if q.id == "T1-A-006"), None)
        if not q_target:
            return HttpResponseNotFound("T1-A-006 not visible")
        services._decorate_question(q_target, answered, visible=visible, respondent_ctx=rctx)

        # Override recommendations with AI selections if the call succeeded.
        if ai_result.get("ok") and ai_result.get("selected"):
            q_target.recommended_laws = ai_result["selected"]
            q_target.recommended_set = set(ai_result["selected"])
        q_target.ai_recommendation = ai_result

    # Pre-check the AI's recommendations. Merge with anything the user
    # already had ticked, so we never LOSE their prior selections; we
    # only ADD the AI's picks on top. User can uncheck what they don't
    # want before hitting Save & continue.
    existing_prior = answered.get("T1-A-006") or {}
    existing_selected = existing_prior.get("selected") if isinstance(existing_prior, dict) else None
    existing_selected = list(existing_selected) if isinstance(existing_selected, list) else []
    merged_selected = list({*existing_selected, *(ai_result.get("selected") or [])})
    display_prior = {
        "selected": merged_selected,
        "other": existing_prior.get("other", "") if isinstance(existing_prior, dict) else "",
    }

    template = flow.partial_template_for(q_target)
    return render(
        request,
        template,
        {
            "question": q_target,
            "prior_answer": display_prior,
            "progress": _normalize_progress(flow.progress_for_role(role, answered, "tier_1")),
            "submit_url": "/q/submit/",
        },
    )


@require_http_methods(["GET"])
def jump_to_position(request):
    """Slider-driven jump to a specific position in the visible flow.

    Accepts ?position=N (1-based). Position must be within already-
    answered territory (or the first-unanswered slot). Anything higher
    is clamped by the services layer so the slider can't escape.
    """
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")
    pos = request.GET.get("position", "").strip()
    with connection.cursor() as cursor:
        ctx = services.get_question_context_by_position(cursor, rid, pos)
    if ctx is None:
        return HttpResponseNotFound("invalid position")
    return _render_ctx(request, ctx)


@require_http_methods(["GET"])
def previous_question(request):
    """Render the visible question immediately BEFORE the user's current
    position (tracked in session). Prefills prior_answer. Returns 404
    if the respondent is already on the first question."""
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")
    current_qid = _current_qid_from_session_or_query(request)
    with connection.cursor() as cursor:
        ctx = services.get_previous_visible_question_context(
            cursor, rid, current_qid
        )
    if ctx is None:
        return HttpResponseNotFound("no previous question")
    return _render_ctx(request, ctx)


@require_http_methods(["GET"])
def next_question(request):
    """Return the current respondent's next question or lifecycle banner."""
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")
    with connection.cursor() as cursor:
        return _dispatch_by_state(request, cursor, rid)


@require_http_methods(["POST"])
@csrf_protect
@require_writable_state
def submit_response(request):
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")

    question_id = request.POST.get("question_id") or request.POST.get("data-question-id")
    if not question_id:
        question_id = request.META.get("HTTP_X_QUESTION_ID")
    if not question_id:
        return HttpResponseBadRequest("question_id required")

    answer_value_json = request.POST.get("answer_value_json")
    other_tools = request.POST.get("other_tools", "").strip()
    other_specify = request.POST.get("other_specify", "").strip()

    # Detect TEXT-type questions so we can accept an empty submit (they're
    # typically optional) and store the answer under the shape the TEXT
    # partial reads back for prefill: {"text": "..."}.
    try:
        from questionnaire.question_bank import QUESTIONS as _Q
        _q_lookup = {q['id']: q for q in _Q}
        _q_type = (_q_lookup.get(question_id) or {}).get('question_type')
        _q_required = (_q_lookup.get(question_id) or {}).get('required', True)
    except Exception:  # noqa: BLE001
        _q_type = None
        _q_required = True

    if _q_type == "TEXT":
        text_val = request.POST.get("answer", "")
        # Strip only leading/trailing whitespace; preserve internal.
        text_val = text_val.strip() if isinstance(text_val, str) else ""
        # Optional TEXT questions accept empty submits (stored as empty string).
        if not text_val and _q_required:
            return HttpResponseBadRequest("answer required")
        answer_value = {"text": text_val}
        is_dont_know = request.POST.get("is_dont_know") == "true"
        with connection.cursor() as cursor:
            services.save_response(
                cursor, rid, question_id, answer_value, is_dont_know
            )
            # First completion auto-generates; post-completion edits do
            # not — user clicks Regenerate on /q/review/.
            try:
                if services.get_next_question_context(cursor, rid) is None:
                    from reports.auto_delivery import on_respondent_complete
                    on_respondent_complete(cursor, rid)
                else:
                    _maybe_deliver_part(cursor, rid, question_id)
            except Exception:  # noqa: BLE001
                import logging
                logging.getLogger(__name__).exception(
                    "post-TEXT auto-delivery trigger failed for %s", rid
                )
            if request.GET.get("next") == "review" or request.POST.get("next") == "review":
                return redirect("questionnaire:review")
            return _dispatch_by_state(request, cursor, rid)
    if answer_value_json:
        try:
            answer_value = json.loads(answer_value_json)
        except json.JSONDecodeError:
            return HttpResponseBadRequest("invalid answer_value_json")
    else:
        answer = request.POST.get("answer")
        answers = request.POST.getlist("answer")
        # TOOL_INVENTORY posts include a companion "other_tools" textarea.
        # If it's present we always emit the dict-with-selected shape so
        # the "other" value never gets dropped when zero checkboxes are
        # ticked (respondent may have ONLY custom tools).
        if other_tools:
            answer_value = {"selected": answers or [], "other": other_tools}
        elif len(answers) > 1:
            answer_value = {"selected": answers}
            if other_specify:
                answer_value["other"] = other_specify
        elif answer:
            answer_value = {"selected": answer}
            if other_specify:
                answer_value["other"] = other_specify
        else:
            matrix = (
                _parse_matrix_grid_from_post(request.POST)
                or _parse_matrix_choice_from_post(request.POST)
            )
            if matrix:
                answer_value = matrix
            else:
                # An empty TOOL_INVENTORY submission (no tools checked,
                # no other-tools text) is still a valid answer — treat
                # zero-check submits from that question as an empty
                # selection rather than a 400.
                if request.POST.get("data-question-type") == "TOOL_INVENTORY" or \
                   request.POST.get("question_id", "").endswith("A-000"):
                    answer_value = {"selected": [], "other": ""}
                else:
                    return HttpResponseBadRequest("answer required")

    is_dont_know = request.POST.get("is_dont_know") == "true"
    with connection.cursor() as cursor:
        services.save_response(
            cursor, rid, question_id, answer_value, is_dont_know
        )
        # Phase 2c: first completion auto-generates + emails the report.
        # Post-completion edits do NOT auto-regenerate — the user clicks
        # "Regenerate report" on /q/review/ once they're done batching
        # edits. Keeps Postmark + WeasyPrint cost bounded to one run per
        # batch instead of one per keystroke.
        try:
            more_ahead = services.get_next_question_context(cursor, rid) is not None
            if not more_ahead:
                from reports.auto_delivery import on_respondent_complete
                on_respondent_complete(cursor, rid)
            else:
                _maybe_deliver_part(cursor, rid, question_id)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).exception(
                "post-save auto-delivery trigger failed for %s", rid
            )
        # Phase 2d: edits from the review page return to the review list.
        if request.GET.get("next") == "review" or request.POST.get("next") == "review":
            return redirect("questionnaire:review")
        return _dispatch_by_state(request, cursor, rid)


# Which audit the visitor is starting. /startaiaudit/ is Pillar I; the
# AI IT Security Audit(TM) and the combined offer (2026-09-27 decision:
# $399 each, $699 together) are the same form with a different instrument.
INSTRUMENT_COPY = {
    "tier_1": {"title": "AI Audit Snapshot", "price": "$399",
               "blurb": "A 30-minute assessment across five dimensions. Get your top-line scores immediately, plus a board-ready report.",
               "meta": "Start your AI Audit Snapshot: answer structured questions about your company's AI use and receive a formal auditor's report with findings. $399."},
    "aiitsa": {"title": "AI IT Security Audit\u2122", "price": "$399",
               "blurb": "143 questions across six security domains, one answer scale. Your dated Baseline Score, the Visibility Triangle, a remediation roadmap and a framework crosswalk, in a four-page pack.",
               "meta": "Start your AI IT Security Audit: a dated, scored Baseline of your AI exposure across six security domains, with the remediation roadmap. $399."},
    "combined": {"title": "AI Audit Snapshot + AI IT Security Audit\u2122", "price": "$699",
                 "blurb": "Both audits in one sitting: the five-dimension business audit and the six-domain security audit. One report set, one price.",
                 "meta": "Start both audits together: the AI Audit Snapshot and the AI IT Security Audit. $699 for the pair."},
}


from billing.pricing import tier_2_price_table


def _instrument_from(request) -> str:
    v = (getattr(request, "_forced_instrument", None)
         or request.POST.get("instrument") or request.GET.get("instrument") or "tier_1")
    v = v.strip().lower()
    return v if v in INSTRUMENT_COPY else "tier_1"


def _tier_from(request) -> str:
    v = (getattr(request, "_forced_tier", None) or request.POST.get("tier") or "tier_1").strip().lower()
    return v if v in ("tier_1", "tier_2") else "tier_1"


TIER_2_COPY = {
    "title": "AI Audit: Self-Service Audit (Tier 2)", "price": "$2,500 to $7,500 by company size",
    "blurb": "A multi-respondent audit: you invite 3 to 25 people across leadership and the workforce, "
             "each answers for their role, and the compiled report shows where they agree and where they "
             "do not. Priced by company size; you pay once, then invite your respondents. Buy both "
             "audits and the second is 25% off.",
    "meta": "Start a Tier 2 Self-Service AI Audit: multi-respondent, board-grade, priced $2,500 to $7,500 by company size; both audits with the second 25% off.",
    "prices": tier_2_price_table(),
}


def start_tier2(request):
    request._forced_tier = "tier_2"
    return start(request)


def start_aiitsa(request):
    request._forced_instrument = "aiitsa"
    return start(request)


def start_combined(request):
    request._forced_instrument = "combined"
    return start(request)


@require_http_methods(["GET", "POST"])
@csrf_protect
def start(request):
    from questionnaire import bot_protection as bp
    instrument = _instrument_from(request)
    tier = _tier_from(request)

    # Marketing attribution: capture utm_* from the query string so we can
    # measure which channel drove each start. Carried through the form as
    # hidden inputs (below) and logged to events when the engagement is
    # created. Truncated to keep payloads sane.
    utm = {
        k: request.GET.get(k, "").strip()[:255]
        for k in ("utm_source", "utm_medium", "utm_campaign",
                  "utm_content", "utm_term")
    }

    if request.method == "GET":
        # Pre-fill the access-code input from ?code=<CODE> so LinkedIn/
        # marketing URLs can include the promo in the query string.
        prefill_code = request.GET.get("code", "").strip()
        # Validate the prefilled code NOW so the page can reassure the
        # visitor the audit is free. Without this, a visitor who clicked a
        # "FREE" ad still saw "enter your code to skip payment" and bounced.
        code_valid = False
        code_free = False
        code_label = ""
        if prefill_code:
            from questionnaire.access_codes import validate_code
            with connection.cursor() as cursor:
                _row = validate_code(cursor, prefill_code)
            if _row is not None:
                code_valid = True
                code_label = _row.label or ""
                code_free = (
                    "full_comp" in (_row.kind or "")
                    or float(_row.percentage or 0) >= 100
                )
        # Click-level attribution: log the LANDING (GET) as its own event
        # so a visit that never submits the form is still measurable.
        #
        # Dedupe is BELT AND BRACES, deliberately:
        #  1. Session key — cheap, catches refreshes within a session.
        #  2. Fingerprint + time window enforced INSIDE the INSERT — catches
        #     the case the session key cannot: two near-simultaneous requests
        #     (redirect chains, link prefetch, the Cloudflare worker proxy)
        #     that both run before either response has set a session cookie.
        #     Session-only dedupe let one real click log twice, 244ms apart,
        #     on 2026-07-29. Do not remove the SQL guard.
        try:
            if any(utm.values()):
                _seen = request.session.get("utm_view_logged") or []
                _key = "|".join([
                    utm["utm_source"], utm["utm_campaign"], utm["utm_content"]
                ])
                if _key not in _seen:
                    import hashlib as _hashlib
                    import json as _json
                    _fp = _hashlib.sha256("|".join([
                        bp._client_ip(request),
                        request.META.get("HTTP_USER_AGENT", "")[:255],
                        _key,
                    ]).encode("utf-8")).hexdigest()[:32]
                    _payload = _json.dumps(
                        {"code": prefill_code, "dedupe": _fp, **utm}
                    )
                    with connection.cursor() as _c:
                        _c.execute(
                            "INSERT INTO events (id, event_type, payload) "
                            "SELECT gen_random_uuid(), %s, %s::jsonb "
                            "WHERE NOT EXISTS ("
                            "  SELECT 1 FROM events"
                            "   WHERE event_type = %s"
                            "     AND created_at > now() - interval '30 minutes'"
                            "     AND payload->>'dedupe' = %s)",
                            ["marketing_attribution_view", _payload,
                             "marketing_attribution_view", _fp],
                        )
                    request.session["utm_view_logged"] = _seen + [_key]
                    request.session.modified = True
        except Exception:  # noqa: BLE001
            pass

        from questionnaire.naics_catalog import SECTORS as NAICS_SECTORS
        return render(
            request,
            "questionnaire/start.html",
            {
                "prefill_code": prefill_code,
                "code_valid": code_valid,
                "code_free": code_free,
                "code_label": code_label,
                "utm": utm,
                "instrument": instrument,
                "tier": tier,
                "prep_slug": {"tier_1": "ai-audit-snapshot", "aiitsa": "ai-it-security-audit", "combined": "both-audits"}[instrument],
                "copy": (TIER_2_COPY if tier == "tier_2" else INSTRUMENT_COPY[instrument]),
                "naics_sectors": NAICS_SECTORS,
                "turnstile_site_key": bp.turnstile_site_key(),
            },
        )

    # --- Bot protection layer 1: honeypot ---
    # Silent success: pretend it worked so bots don't retune. Do not
    # create any DB rows, do not send any email.
    if bp.is_honeypot_hit(request):
        return redirect("questionnaire:start")

    # --- Bot protection layer 2: rate limit (3 POSTs/hr/IP) ---
    if bp.is_rate_limited(request, key_suffix="start"):
        from django.http import HttpResponse
        return HttpResponse(
            "Too many attempts. Please try again in an hour.",
            status=429,
            content_type="text/plain",
        )

    # --- Bot protection layer 3: Cloudflare Turnstile ---
    if not bp.verify_turnstile(request):
        from questionnaire.naics_catalog import SECTORS as NAICS_SECTORS
        return render(
            request,
            "questionnaire/start.html",
            {
                "prefill_values": {k: request.POST.get(k, "") for k in [
                    "email", "first_name", "middle_name", "last_name",
                    "role", "company_name",
                    "company_industry", "company_size_bracket",
                    "annual_revenue", "geographic_footprint",
                ]},
                "prefill_code": request.POST.get("access_code", ""),
                "instrument": instrument,
                "tier": tier,
                "prep_slug": {"tier_1": "ai-audit-snapshot", "aiitsa": "ai-it-security-audit", "combined": "both-audits"}[instrument],
                "copy": (TIER_2_COPY if tier == "tier_2" else INSTRUMENT_COPY[instrument]),
                "naics_sectors": NAICS_SECTORS,
                "turnstile_site_key": bp.turnstile_site_key(),
                "access_code_error": (
                    "We could not verify you are human. Please try again."
                ),
            },
            status=400,
        )

    required = [
        "email",
        "first_name",
        "last_name",
        "role",
        "company_name",
        "company_industry",
        "company_size_bracket",
        "annual_revenue",
        "geographic_footprint",
    ]
    values = {k: request.POST.get(k, "").strip() for k in required}
    # Middle name is optional — read separately and don't include in missing check.
    values["middle_name"] = request.POST.get("middle_name", "").strip()
    missing = [k for k, v in values.items() if k != "middle_name" and not v]
    if missing:
        return HttpResponseBadRequest(
            f"Missing fields: {', '.join(missing)}"
        )
    # Combine first / middle / last into the single 'name' the DB stores.
    values["name"] = " ".join(
        part for part in (
            values["first_name"], values["middle_name"], values["last_name"]
        ) if part
    )

    # Optional access code - promotional/tester full-comp code.
    submitted_code = request.POST.get("access_code", "").strip()
    access_code_row = None
    if submitted_code:
        from questionnaire.access_codes import validate_code
        with connection.cursor() as cursor:
            access_code_row = validate_code(cursor, submitted_code)
        if access_code_row is None:
            # Re-render the form with the user's inputs preserved and an
            # error surface on the code field. Do NOT proceed to create
            # an engagement.
            from questionnaire.naics_catalog import SECTORS as NAICS_SECTORS
            return render(
                request,
                "questionnaire/start.html",
                {
                    "prefill_code": submitted_code,
                    "prefill_values": values,
                    "instrument": instrument,
                    "tier": tier,
                "prep_slug": {"tier_1": "ai-audit-snapshot", "aiitsa": "ai-it-security-audit", "combined": "both-audits"}[instrument],
                    "copy": (TIER_2_COPY if tier == "tier_2" else INSTRUMENT_COPY[instrument]),
                    "naics_sectors": NAICS_SECTORS,
                    "access_code_error": (
                        "That code is not recognized, has already been "
                        "fully redeemed, or has expired. Double-check "
                        "the code or continue without one."
                    ),
                },
                status=400,
            )

    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                rid = services.create_engagement_and_respondent(
                    cursor,
                    email=values["email"],
                    name=values["name"],
                    role=values["role"],
                    company_name=values["company_name"],
                    company_industry=values["company_industry"],
                    company_size_bracket=values["company_size_bracket"],
                    annual_revenue=values["annual_revenue"],
                    geographic_footprint=values["geographic_footprint"],
                    access_code_row=access_code_row,
                    first_name=values["first_name"],
                    middle_name=values["middle_name"],
                    last_name=values["last_name"],
                    instrument=instrument,
                    tier=tier,
                )
    except ValueError as exc:
        # Currently the only ValueError services raises is the
        # access_code_exhausted race. Re-render the form with a friendly
        # error rather than blow up.
        if str(exc) == "access_code_exhausted":
            from questionnaire.naics_catalog import SECTORS as NAICS_SECTORS
            return render(
                request,
                "questionnaire/start.html",
                {
                    "prefill_values": values,
                    "instrument": instrument,
                    "tier": tier,
                "prep_slug": {"tier_1": "ai-audit-snapshot", "aiitsa": "ai-it-security-audit", "combined": "both-audits"}[instrument],
                    "copy": (TIER_2_COPY if tier == "tier_2" else INSTRUMENT_COPY[instrument]),
                    "naics_sectors": NAICS_SECTORS,
                    "access_code_error": (
                        "That code was just fully redeemed by another "
                        "user before you finished submitting. Try a "
                        "different code or continue without one."
                    ),
                },
                status=409,
            )
        raise

    request.session["respondent_id"] = rid

    # Answers given on the free /aipolicy/ page carry over, so the buyer is
    # not asked the same questions twice. Non-fatal: a failure here only
    # means they answer those questions again.
    try:
        from questionnaire.policy_taste_views import prefill_from_taste
        with transaction.atomic():
            with connection.cursor() as _c:
                prefill_from_taste(_c, rid, values["email"], instrument, tier)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).exception(
            "policy taste prefill failed for %s", rid
        )

    # Marketing attribution: log utm_* (from hidden form fields carried
    # over from the landing query string) against this new respondent so
    # we can measure which channel drove the start. Non-fatal.
    try:
        _utm = {
            k: request.POST.get(k, "").strip()[:255]
            for k in ("utm_source", "utm_medium", "utm_campaign",
                      "utm_content", "utm_term")
        }
        if any(_utm.values()):
            import json as _json
            with connection.cursor() as _c:
                _c.execute(
                    "INSERT INTO events (id, event_type, payload) "
                    "VALUES (gen_random_uuid(), %s, %s::jsonb)",
                    ["marketing_attribution",
                     _json.dumps({"respondent_id": str(rid), **_utm})],
                )
    except Exception:  # noqa: BLE001
        pass

    # Fire-and-forget resume-link email. The user gets a 30-day-valid
    # personal link so they can pick up from any device, any time. Non-
    # fatal: any failure is logged to events.resume_link_sent; the
    # browser session cookie still lets this tab continue.
    try:
        send_resume_email_async(
            respondent_id=rid,
            email=values["email"],
            name=values["name"],
            company=values["company_name"],
        )
    except Exception:  # noqa: BLE001
        # Belt and suspenders - the async wrapper already catches, but
        # do not let anything here block the redirect.
        pass

    if tier == "tier_2":
        # Tier 2: the buyer lands on the respondents dashboard, not the
        # questionnaire. Their own respondent row is there with a link to
        # answer for their role. Payment (or a comped code) precedes
        # invitations, per Part B-1 S.3.1; the dashboard enforces it.
        with connection.cursor() as _c:
            _c.execute("SELECT engagement_id::text FROM respondents WHERE id = %s", [rid])
            _eng = _c.fetchone()[0]
        ids = set(request.session.get("buyer_engagements", []))
        ids.add(_eng)
        request.session["buyer_engagements"] = list(ids)
        return redirect("engagements:respondents", engagement_id=_eng)
    return redirect("questionnaire:attest")


@require_http_methods(["GET", "POST"])
@csrf_protect
def attest(request):
    rid = _resolve_respondent_id(request)
    if not rid:
        return HttpResponseNotFound("respondent_id required")

    if request.method == "GET":
        return render(
            request,
            "questionnaire/attestation_modal.html",
            {"attestation_text": CURRENT_TIER_1_ATTESTATION},
        )

    return _attest_post(request)


@require_writable_state
def _attest_post(request):
    rid = _resolve_respondent_id(request)
    with connection.cursor() as cursor:
        services.sign_attestation(cursor, rid, CURRENT_TIER_1_ATTESTATION)
    return redirect("questionnaire:next_question")


@require_http_methods(["GET"])
def resume(request, token: str):
    rid = session_module.parse_resume_token(token)
    if rid is None:
        return HttpResponseNotFound("resume link invalid or expired")
    request.session["respondent_id"] = rid
    return redirect("questionnaire:next_question")

# ---------------------------------------------------------------------------
# AI Exposure Score — short entry funnel
#
# Why: the full audit asks for eight identifying fields before question one,
# and cold paid traffic will not pay that. Campaigns v1 and v2 both delivered
# clicks that converted to ~zero starts. This funnel asks for nothing, scores
# instantly in the browser, shows a real result, and only then offers the
# full audit. Every step logs to events so the drop-off is measurable.
# ---------------------------------------------------------------------------

_XS_EVENT_TYPES = {
    "exposure_score_started",
    "exposure_score_completed",
    "exposure_score_email",
}


@require_http_methods(["GET"])
@ensure_csrf_cookie
def exposure_score(request):
    """Render the 5-question AI Exposure Score screener.

    Deliberately has no form, no email gate and no access code. The questions
    and scoring weights are rendered into the page so the browser can score
    with no round trip; the server re-scores on log for a trustworthy number.
    """
    from questionnaire import exposure_score as xs

    utm = {
        k: request.GET.get(k, "").strip()[:255]
        for k in ("utm_source", "utm_medium", "utm_campaign",
                  "utm_content", "utm_term")
    }

    questions_json = [
        {
            "id": q["id"],
            "prompt": q["prompt"],
            "help": q.get("help", ""),
            "options": [
                {"value": v, "label": lbl, "points": pts}
                for v, lbl, pts in q["options"]
            ],
        }
        for q in xs.QUESTIONS
    ]
    bands_json = [
        {"low": low, "high": high, "name": name, "message": msg}
        for low, high, name, msg in xs.BANDS
    ]
    flags_json = [
        {"question": qid, "value": val, "message": msg}
        for qid, val, msg in xs.FLAGS
    ]

    return render(
        request,
        "questionnaire/exposure_score.html",
        {
            "questions_json": questions_json,
            "bands_json": bands_json,
            "flags_json": flags_json,
            "utm_json": utm,
        },
    )


@require_http_methods(["POST"])
@csrf_protect
def exposure_score_log(request):
    """Log an exposure-score funnel step. Fire-and-forget from the browser.

    Never raises at the caller: the front end must not break because logging
    failed, and this endpoint is public so it must not 500 on junk input.
    """
    from django.http import JsonResponse

    from questionnaire import exposure_score as xs

    try:
        body = json.loads((request.body or b"{}").decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False}, status=400)

    if not isinstance(body, dict):
        return JsonResponse({"ok": False}, status=400)

    event_name = body.get("event")
    if event_name not in _XS_EVENT_TYPES:
        return JsonResponse({"ok": False}, status=400)

    raw_answers = body.get("answers")
    answers = {}
    if isinstance(raw_answers, dict):
        answers = {
            str(k)[:64]: str(v)[:64]
            for k, v in list(raw_answers.items())[:20]
        }

    raw_utm = body.get("utm")
    utm = {}
    if isinstance(raw_utm, dict):
        utm = {
            str(k)[:64]: str(v)[:255]
            for k, v in list(raw_utm.items())[:10]
        }

    # Re-score server-side. Never trust the browser's number.
    scored = xs.score_answers(answers)

    payload = {
        "answers": answers,
        "utm": utm,
        "score": scored["score"],
        "band": scored["band"],
        "complete": scored["complete"],
        "answered": scored["answered"],
    }

    email = body.get("email")
    if event_name == "exposure_score_email" and isinstance(email, str):
        email = email.strip()[:255]
        if "@" in email:
            payload["email"] = email

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO events (id, event_type, payload) "
                "VALUES (gen_random_uuid(), %s, %s::jsonb)",
                [event_name, json.dumps(payload)],
            )
    except Exception:  # noqa: BLE001
        return JsonResponse({"ok": False}, status=200)

    return JsonResponse({"ok": True, "score": scored["score"]})


# ---------------------------------------------------------------------------
# Multi-respondent magic link (Part B-1 S.4.1): /r/<token>/
# ---------------------------------------------------------------------------

@require_http_methods(["GET"])
def respondent_link(request, token: str):
    """Invited respondent arrives from their email.

    The token is the same HMAC+timestamp form as Tier 1 resume links, but
    its lifetime is the engagement's: 30 days plus 30 per buyer extension,
    to a maximum of 90 (B-1 S.4.1). Tokens are deliberately not rotated on
    use, so the same email link resumes across sessions.
    """
    from engagements.invitations import token_max_age_seconds

    # Parse once with the maximum possible lifetime, then enforce the
    # engagement's actual lifetime below -- we need the respondent id to
    # know which engagement (and therefore which extension count) applies.
    rid = session_module.parse_resume_token(token, max_age_seconds=token_max_age_seconds(99))
    if rid is None:
        return HttpResponseNotFound("This invitation link is invalid.")

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT r.status, r.invitation_sent_at, e.extension_count,
                   r.attestation_signed_at IS NOT NULL
            FROM respondents r JOIN engagements e ON e.id = r.engagement_id
            WHERE r.id = %s
            """,
            [rid],
        )
        row = cursor.fetchone()
        if row is None:
            return HttpResponseNotFound("This invitation link is invalid.")
        status, sent_at, ext, attested = row
        if status == "removed":
            return HttpResponseNotFound("This invitation has been withdrawn by the audit buyer.")
        if sent_at is not None:
            from django.utils import timezone
            age = (timezone.now() - sent_at).total_seconds()
            if age > token_max_age_seconds(ext or 0):
                return HttpResponseNotFound(
                    "This invitation link has expired. Ask the audit buyer to extend or re-send it.")
        if status == "invited":
            cursor.execute(
                "UPDATE respondents SET status = 'in_progress', started_at = coalesce(started_at, NOW()) "
                "WHERE id = %s", [rid],
            )

    request.session["respondent_id"] = rid
    return redirect("questionnaire:next_question" if attested else "questionnaire:attest")
