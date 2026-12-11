"""Pipeline stages. Code decides when each runs and stops; models decide
what to search, how to rate, what to challenge, and which verdict applies."""

from __future__ import annotations

import asyncio
import json

from ..agents.prompts import ADJUDICATION_VOTE_NOTE, CONSENSUS_GUARD_NOTE, debate_instructions, system_prompt
from ..checks import corroboration_counts, run_hard_checks, validate_citations
from ..events import (
    AgentFailed,
    CitationRejected,
    DebateMessagePayload,
    EventType,
    EvidenceRated,
    HardCheckResultPayload,
    PositionRevised,
    PositionStated,
    RecheckRequested,
    StageFinished,
    StageStarted,
)
from ..llm import Message
from ..schemas import (
    AdjudicatorOutput,
    AgentRole,
    DebateMessage,
    Evidence,
    EvidenceRatings,
    EvaluationOutput,
    FirstPassResult,
    Position,
    RecheckDecision,
    RequestedAction,
    Stage,
    Stance,
    Verdict,
    VerdictLabel,
)
from .context import AgentError, BudgetExhausted, RunContext, fence
from .investigator import StepBudget, run_investigator

O = AgentRole.ORCHESTRATOR
NEEDS_CITATIONS = {VerdictLabel.SUPPORTED, VerdictLabel.REFUTED, VerdictLabel.CONFLICTING_EVIDENCE}


def _started(ctx: RunContext, stage: Stage, round: int | None = None) -> None:
    ctx.emit(EventType.STAGE_STARTED, O, StageStarted(stage=stage, round=round))


def _finished(ctx: RunContext, stage: Stage, reason: str, round: int | None = None) -> None:
    ctx.emit(EventType.STAGE_FINISHED, O, StageFinished(stage=stage, round=round, reason=reason))


def _agent_failed(ctx: RunContext, agent: AgentRole, stage: Stage, err: Exception, will_continue: bool) -> None:
    ctx.emit(EventType.AGENT_FAILED, agent, AgentFailed(stage=stage, error=str(err) or type(err).__name__, will_continue=will_continue))


def evidence_block(ctx: RunContext, evidence: list[Evidence], *, ratings: bool = True) -> str:
    """Evidence for a model prompt. Quotes come from retrieved pages, so the
    block is marked untrusted. Agents refer to items by ID (design: messages
    cite IDs rather than restating sources)."""
    rows = []
    for e in evidence:
        src = ctx.store.get_source(ctx.investigation_id, e.source_id)
        s = src[0] if src else None
        row = {
            "evidence_id": e.id,
            "stance": e.stance,
            "quote": e.quote,
            "retrieved_by": e.retrieved_by,
            "source": {"source_id": e.source_id, "title": s and s.title, "url": s and (s.url or s.benchmark_doc_id),
                       "published": s and s.published_at and s.published_at.date().isoformat()},
        }
        if e.hard_checks and e.hard_checks.duplicate_of:
            row["duplicate_of"] = e.hard_checks.duplicate_of
        if ratings and e.ratings:
            row["ratings"] = e.ratings.model_dump(mode="json", exclude_none=True)
        rows.append(row)
    return f'<evidence untrusted="true">\n{fence(json.dumps(rows, indent=1))}\n</evidence>'


# ---------------------------------------------------------------------------
# First pass
# ---------------------------------------------------------------------------

FIRST_PASS_TASK = "Investigate the claim. Your goal: {goal}"
GOALS = {
    AgentRole.RESEARCH: "find the best evidence in either direction.",
    AgentRole.SKEPTIC: "try to falsify the claim.",
    AgentRole.SINGLE: "find the best evidence in either direction and decide a position.",
}


async def first_pass_agent(ctx: RunContext, agent: AgentRole, searches: int, documents: int) -> bool:
    try:
        result, _ = await run_investigator(
            ctx, agent, Stage.FIRST_PASS, FIRST_PASS_TASK.format(goal=GOALS[agent]),
            StepBudget(searches, documents, "first_pass_searches", "first_pass_documents"),
        )
    except BudgetExhausted:
        # Out of non-reserved budget: not a failure. The agent ends with no
        # position on the evidence, and the run still reaches the Adjudicator (FR-17).
        result = FirstPassResult(
            evidence=[],
            position=Position(label=VerdictLabel.INSUFFICIENT_EVIDENCE,
                              rationale="Token budget ran out before this agent finished."),
            open_questions=["Investigation cut short by the token budget."],
        )
    except AgentError as e:
        ctx.failed_agents.add(agent)
        _agent_failed(ctx, agent, Stage.FIRST_PASS, e, will_continue=True)
        return False
    ctx.positions[agent] = result.position
    ctx.open_questions[agent] = result.open_questions
    ctx.emit(EventType.POSITION_STATED, agent, PositionStated(
        stage=Stage.FIRST_PASS, position=result.position, open_questions=result.open_questions))
    return True


async def first_pass(ctx: RunContext) -> None:
    """Research and Skeptic in parallel. Each builds its own context from
    scratch, so neither can see the other's work (FR-3, AC-2)."""
    _started(ctx, Stage.FIRST_PASS)
    lim = ctx.config.limits
    ok = await asyncio.gather(
        first_pass_agent(ctx, AgentRole.RESEARCH, lim.first_pass_searches, lim.first_pass_documents),
        first_pass_agent(ctx, AgentRole.SKEPTIC, lim.first_pass_searches, lim.first_pass_documents),
    )
    reason = "completed" if all(ok) else ("agent_failed" if any(ok) else "both_agents_failed")
    _finished(ctx, Stage.FIRST_PASS, reason)


async def single_agent_pass(ctx: RunContext) -> None:
    """B0: one agent with the combined first-pass limits of Research + Skeptic."""
    _started(ctx, Stage.FIRST_PASS)
    lim = ctx.config.limits
    ok = await first_pass_agent(ctx, AgentRole.SINGLE, 2 * lim.first_pass_searches, 2 * lim.first_pass_documents)
    _finished(ctx, Stage.FIRST_PASS, "completed" if ok else "agent_failed")


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


async def evaluate(ctx: RunContext, round: int | None = None) -> None:
    """Hard checks (code) then Source Evaluator (model, B3 only) on evidence
    not yet evaluated. Evidence is never evaluated twice (FR-13)."""
    new = [e for e in ctx.evidence() if e.id not in ctx.evaluated_ids]
    if not new:
        return
    _started(ctx, Stage.EVALUATION, round)
    earlier = []
    for e in ctx.evidence():
        if e.id in ctx.evaluated_ids:
            src = ctx.store.get_source(ctx.investigation_id, e.source_id)
            if src:
                earlier.append((e, src[0]))

    for e in new:
        found = ctx.store.get_source(ctx.investigation_id, e.source_id)
        source, content = (found if found else (None, None))
        result = run_hard_checks(e, source, content, earlier)
        e.hard_checks = result
        e.eligible = result.passed
        e.exclusion_reason = None if result.passed else {
            "quote_not_found": "Quote does not appear in the retrieved document.",
            "source_unavailable": "Source could not be retrieved.",
        }.get(result.reason or "", result.reason)
        ctx.store.save_evidence(ctx.investigation_id, e)
        ctx.emit(EventType.HARD_CHECK_RESULT, O, HardCheckResultPayload(
            evidence_id=e.id, result=result, eligible=e.eligible, exclusion_reason=e.exclusion_reason))
        if source is not None:
            earlier.append((e, source))

    eligible_new = [e for e in new if e.eligible]
    model_ratings: dict[str, EvidenceRatings] = {}
    if ctx.config.source_evaluator and eligible_new:
        try:
            out = await ctx.call(AgentRole.SOURCE_EVALUATOR, [
                Message("system", system_prompt(AgentRole.SOURCE_EVALUATOR, ctx.config)),
                Message("user", f"<claim>{fence(ctx.claim)}</claim>\n\nRate these evidence items:\n{evidence_block(ctx, eligible_new)}"),
            ], EvaluationOutput, Stage.EVALUATION)
            wanted = {e.id for e in eligible_new}
            for r in out.ratings:
                if r.evidence_id in wanted:  # ignore ratings for IDs it wasn't given
                    model_ratings[r.evidence_id] = EvidenceRatings(
                        relevance=r.relevance, directness=r.directness, independence=r.independence,
                        provenance=r.provenance, warnings=r.warnings)
        except (AgentError, BudgetExhausted) as err:
            _agent_failed(ctx, AgentRole.SOURCE_EVALUATOR, Stage.EVALUATION, err, will_continue=True)

    for e in eligible_new:
        r = model_ratings.get(e.id)
        if r is None:
            r = EvidenceRatings()
            if ctx.config.source_evaluator:
                r.warnings.append("Not rated by the Source Evaluator.")
        _apply_recency(ctx, e, r)
        e.ratings = r
        ctx.store.save_evidence(ctx.investigation_id, e)

    # Corroboration is derived by code over all evidence, so earlier items get
    # updated counts too; only new items get an event (they're the ones rated now).
    everything = ctx.evidence()
    counts = corroboration_counts(everything)
    new_ids = {e.id for e in eligible_new}
    for e in everything:
        if e.id in counts and e.ratings is not None and e.ratings.corroboration_count != counts[e.id]:
            e.ratings.corroboration_count = counts[e.id]
            ctx.store.save_evidence(ctx.investigation_id, e)
    for e in ctx.evidence(sorted(new_ids, key=ctx.evidence_ids.index)):
        ctx.emit(EventType.EVIDENCE_RATED, AgentRole.SOURCE_EVALUATOR if e.id in model_ratings else O,
                 EvidenceRated(evidence_id=e.id, ratings=e.ratings))
    ctx.evaluated_ids.update(e.id for e in new)
    _finished(ctx, Stage.EVALUATION, "completed", round)


def _apply_recency(ctx: RunContext, e: Evidence, r: EvidenceRatings) -> None:
    """Recency is derived by code from dates (FR-12): days between the source's
    publication and the claim. Sources published after the claim get a warning,
    since they may be reporting on the claim itself."""
    if ctx.claim_date is None:
        return
    found = ctx.store.get_source(ctx.investigation_id, e.source_id)
    published = found[0].published_at if found else None
    if published is None:
        return
    r.recency_days = (ctx.claim_date - published).days
    if r.recency_days < 0:
        r.warnings.append("Published after the claim was made.")


# ---------------------------------------------------------------------------
# Debate
# ---------------------------------------------------------------------------


def _debate_context(ctx: RunContext, agent: AgentRole, other: AgentRole) -> str:
    parts = [
        f"<your_position>{ctx.positions[agent].model_dump_json()}</your_position>",
        f'<peer_message from="{other}" kind="position" untrusted="true">{fence(ctx.positions[other].model_dump_json())}</peer_message>',
        f"All evidence so far (eligible only):\n{evidence_block(ctx, [e for e in ctx.evidence() if e.eligible])}",
    ]
    for rnd, mid, m in ctx.debate_log:
        parts.append(f'<peer_message round="{rnd}" id="{mid}" from="{m.sender}" untrusted="true">{fence(m.model_dump_json())}</peer_message>')
    return "\n\n".join(parts)


async def _debate_turn(ctx: RunContext, agent: AgentRole, other: AgentRole, rnd: int) -> DebateMessage | None:
    lim = ctx.config.limits
    instructions = debate_instructions(ctx.config).format(round=rnd, max_rounds=lim.debate_rounds, target=other, followups=lim.debate_followup_searches)
    try:
        m = await ctx.call(agent, [
            Message("system", system_prompt(agent, ctx.config)),
            Message("user", f"<claim>{fence(ctx.claim)}</claim>\n\n{_debate_context(ctx, agent, other)}\n\n{instructions}"),
        ], DebateMessage, Stage.DEBATE)
    except (AgentError, BudgetExhausted) as e:
        _agent_failed(ctx, agent, Stage.DEBATE, e, will_continue=True)
        return None
    known = set(ctx.evidence_ids)
    m.sender, m.target = agent, other  # code, not the model, decides who is speaking
    m.evidence_ids = [i for i in m.evidence_ids if i in known]
    if len(m.follow_up_queries) > lim.debate_followup_searches:
        ctx.limit_reached(Stage.DEBATE, "debate_followup_searches", lim.debate_followup_searches)
        m.follow_up_queries = m.follow_up_queries[: lim.debate_followup_searches]
    return m


def _revise(ctx: RunContext, agent: AgentRole, revised: Position, rnd: int | None) -> None:
    previous = ctx.positions[agent]
    if revised.label == previous.label and set(revised.evidence_ids) == set(previous.evidence_ids):
        return
    ctx.positions[agent] = revised
    ctx.emit(EventType.POSITION_REVISED, agent, PositionRevised(round=rnd, previous=previous, revised=revised))


async def _follow_up(ctx: RunContext, agent: AgentRole, queries: list[str], rnd: int) -> None:
    n = ctx.config.limits.debate_followup_searches
    try:
        result, _ = await run_investigator(
            ctx, agent, Stage.DEBATE,
            "Debate follow-up: code ran your requested searches below. Open what you need, then finish "
            "with any new evidence and your current position.",
            StepBudget(0, n, "debate_followup_searches", "debate_followup_searches"),
            shared_context=_debate_context(ctx, agent, AgentRole.SKEPTIC if agent == AgentRole.RESEARCH else AgentRole.RESEARCH),
            seed_queries=queries,
        )
    except (AgentError, BudgetExhausted) as e:
        _agent_failed(ctx, agent, Stage.DEBATE, e, will_continue=True)
        return
    if result.position.label != ctx.positions[agent].label:
        _revise(ctx, agent, result.position, rnd)


async def debate(ctx: RunContext) -> None:
    """At most `debate_rounds` simultaneous rounds (FR-6). Both agents answer
    in parallel and see only earlier rounds. Stops early when neither raises
    a challenge or follow-up (FR-7), or when time or budget runs out."""
    R, S = AgentRole.RESEARCH, AgentRole.SKEPTIC
    lim = ctx.config.limits
    for rnd in range(1, lim.debate_rounds + 1):
        if ctx.non_reserved_left() <= 0:
            ctx.limit_reached(Stage.DEBATE, "token_cap", lim.token_cap or 0)
            return
        if not ctx.retrieval_open(Stage.DEBATE):
            return
        _started(ctx, Stage.DEBATE, rnd)
        msgs = await asyncio.gather(_debate_turn(ctx, R, S, rnd), _debate_turn(ctx, S, R, rnd))
        for m in msgs:
            if m is None:
                continue
            mid = ctx.new_message_id()
            ctx.debate_log.append((rnd, mid, m))
            ctx.emit(EventType.DEBATE_MESSAGE, m.sender, DebateMessagePayload(round=rnd, message_id=mid, message=m))
            if m.position_revision is not None:
                m.position_revision.evidence_ids = [i for i in m.position_revision.evidence_ids if i in set(ctx.evidence_ids)]
                _revise(ctx, m.sender, m.position_revision, rnd)
        follow = [m for m in msgs if m and m.requested_action == RequestedAction.FOLLOW_UP_SEARCH and m.follow_up_queries]
        if follow and ctx.retrieval_open(Stage.DEBATE):
            await asyncio.gather(*(_follow_up(ctx, m.sender, m.follow_up_queries, rnd) for m in follow))
            await evaluate(ctx, rnd)
        active = any(m and m.requested_action in (RequestedAction.CHALLENGE, RequestedAction.FOLLOW_UP_SEARCH) for m in msgs)
        _finished(ctx, Stage.DEBATE, "completed" if active else "no_new_challenges", rnd)
        if not active:
            return
    ctx.limit_reached(Stage.DEBATE, "debate_rounds", lim.debate_rounds)


# ---------------------------------------------------------------------------
# Adjudication
# ---------------------------------------------------------------------------


def _adjudication_input(ctx: RunContext, note: str = "") -> list[Message]:
    ev = ctx.evidence()
    eligible = [e for e in ev if e.eligible]
    excluded = [{"evidence_id": e.id, "reason": e.exclusion_reason} for e in ev if not e.eligible]
    positions = {str(a): p.model_dump(mode="json") for a, p in ctx.positions.items()}
    parts = [
        f"<claim>{fence(ctx.claim)}</claim>",
        f"Eligible evidence (cite only these IDs):\n{evidence_block(ctx, eligible, ratings=True)}",
        f"Excluded evidence (cannot be cited): {json.dumps(excluded)}",
        f'<peer_message kind="positions" untrusted="true">{fence(json.dumps(positions))}</peer_message>',
    ]
    if ctx.failed_agents:
        parts.append(f"Missing roles (failed): {sorted(ctx.failed_agents)}")
    for rnd, mid, m in ctx.debate_log:
        parts.append(f'<peer_message round="{rnd}" id="{mid}" from="{m.sender}" untrusted="true">{fence(m.model_dump_json())}</peer_message>')
    if note:
        parts.append(note)
    return [Message("system", system_prompt(AgentRole.ADJUDICATOR, ctx.config)), Message("user", "\n\n".join(parts))]


def _check_verdict(ctx: RunContext, v: Verdict) -> list[tuple[str, str]]:
    """Returns rejected citations; empty means the verdict can be accepted."""
    check = validate_citations(v.citations, lambda i: ctx.store.get_evidence(ctx.investigation_id, i), ctx.content)
    for ev_id, reason in check.rejected:
        ctx.emit(EventType.CITATION_REJECTED, O, CitationRejected(evidence_id=ev_id, reason=reason))
    v.citations = check.valid
    if v.label in NEEDS_CITATIONS and not check.valid:
        return check.rejected + [("", "a non-insufficient verdict needs at least one valid citation")]
    return check.rejected


async def _recheck(ctx: RunContext, queries: list[str]) -> None:
    lim = ctx.config.limits
    _started(ctx, Stage.RECHECK)
    if len(queries) > lim.recheck_searches:
        ctx.limit_reached(Stage.RECHECK, "recheck_searches", lim.recheck_searches)
    try:
        # Code runs the searches; Research only opens results and extracts
        # exact quotes, so the new evidence goes through the same checks.
        await run_investigator(
            ctx, AgentRole.RESEARCH, Stage.RECHECK,
            "Recheck requested by the Adjudicator. Code ran the searches below. Open what is relevant and "
            "finish with exact quotes as evidence.",
            StepBudget(0, lim.recheck_searches, "recheck_searches", "recheck_searches"),
            seed_queries=queries[: lim.recheck_searches], reserved=True,
        )
    except (AgentError, BudgetExhausted) as e:
        _agent_failed(ctx, AgentRole.RESEARCH, Stage.RECHECK, e, will_continue=True)
    _finished(ctx, Stage.RECHECK, "completed")
    await evaluate(ctx)


def _consensus(ctx: RunContext) -> VerdictLabel | None:
    """The label both investigators ended the debate on, if they agree."""
    labels = [ctx.positions[a].label for a in (AgentRole.RESEARCH, AgentRole.SKEPTIC) if a in ctx.positions]
    return labels[0] if len(labels) == 2 and labels[0] == labels[1] else None


async def adjudicate(ctx: RunContext) -> None:
    """Verdict, or one recheck then a verdict. Invalid output gets one repair
    attempt; a verdict whose citations don't all resolve gets one more; then
    the run is inconclusive (FR-9, FR-19).

    Consensus guard (B4): a verdict that overrules a unanimous debate is sent
    back once with a request to justify it. If the Adjudicator still overrules,
    the verdict stands but says so in its qualifications, so the report shows it."""
    _started(ctx, Stage.ADJUDICATION)
    rechecks_left = ctx.config.limits.rechecks
    note = ""
    repairs = 1
    consensus = _consensus(ctx) if ctx.config.consensus_guard else None
    guard_asked = False
    while True:
        try:
            out = await ctx.call(AgentRole.ADJUDICATOR, _adjudication_input(ctx, note), AdjudicatorOutput, Stage.ADJUDICATION, reserved=True)
        except (AgentError, BudgetExhausted) as e:
            _agent_failed(ctx, AgentRole.ADJUDICATOR, Stage.ADJUDICATION, e, will_continue=False)
            ctx.inconclusive_reason = f"adjudicator failed: {e}"
            break
        if isinstance(out.output, RecheckDecision):
            if rechecks_left > 0 and ctx.retrieval_open(Stage.ADJUDICATION):
                rechecks_left -= 1
                ctx.emit(EventType.RECHECK_REQUESTED, AgentRole.ADJUDICATOR, RecheckRequested(request=out.output.recheck))
                await _recheck(ctx, out.output.recheck.queries)
                note = "The recheck is done; its evidence is included above. You must now return a verdict."
                continue
            if rechecks_left <= 0:
                ctx.limit_reached(Stage.ADJUDICATION, "rechecks", ctx.config.limits.rechecks)
            if repairs == 0:
                ctx.inconclusive_reason = "adjudicator requested a recheck after none were allowed"
                break
            repairs -= 1
            note = "No recheck is available. You must return a verdict now."
            continue
        verdict = out.output.verdict
        rejected = _check_verdict(ctx, verdict)
        if not rejected:
            if consensus is not None and verdict.label != consensus:
                if not guard_asked:
                    guard_asked = True
                    note = CONSENSUS_GUARD_NOTE.format(consensus=str(consensus), label=str(verdict.label))
                    continue
                verdict.qualifications.append(
                    f"The Adjudicator overruled both investigators, who concluded {consensus}.")
            ctx.verdict = verdict
            break
        if repairs == 0:
            ctx.inconclusive_reason = f"verdict citations did not resolve: {rejected}"
            break
        repairs -= 1
        note = f"Your verdict was rejected. These citations are invalid: {rejected}. Cite only eligible evidence IDs."
    if ctx.verdict is not None and ctx.config.adjudication_votes > 1:
        await _vote(ctx, consensus)
    _finished(ctx, Stage.ADJUDICATION, "completed" if ctx.verdict else "no_valid_verdict")


async def _vote(ctx: RunContext, consensus: VerdictLabel | None) -> None:
    """Self-consistent adjudication (B5). The verdict reached above (after any recheck
    and the consensus guard) is the first vote; more independent verdicts are drawn on
    the same evidence and debate. The majority label wins; if every vote differs, the
    first verdict stands. A vote that asks for a recheck or cites invalid evidence
    abstains. The tally goes into the verdict's qualifications, so the report shows it."""
    votes = [ctx.verdict]
    for _ in range(ctx.config.adjudication_votes - 1):
        try:
            out = await ctx.call(AgentRole.ADJUDICATOR, _adjudication_input(ctx, ADJUDICATION_VOTE_NOTE),
                                 AdjudicatorOutput, Stage.ADJUDICATION, reserved=True)
        except (AgentError, BudgetExhausted) as e:
            _agent_failed(ctx, AgentRole.ADJUDICATOR, Stage.ADJUDICATION, e, will_continue=True)
            break
        if isinstance(out.output, RecheckDecision) or _check_verdict(ctx, out.output.verdict):
            votes.append(None)  # abstains
            continue
        votes.append(out.output.verdict)
    tally: dict[VerdictLabel, int] = {}
    for v in votes:
        if v is not None:
            tally[v.label] = tally.get(v.label, 0) + 1
    winner = max(tally, key=lambda lab: tally[lab])  # ties keep insertion order: the first verdict's label
    if tally[winner] >= 2 and winner != ctx.verdict.label:
        ctx.verdict = next(v for v in votes if v is not None and v.label == winner)
    shown = ", ".join(str(v.label) if v is not None else "abstained" for v in votes)
    ctx.verdict.qualifications.append(f"Adjudicator votes ({len(votes)}): {shown}.")
    overruled = f"The Adjudicator overruled both investigators, who concluded {consensus}."
    if consensus is not None and ctx.verdict.label != consensus and overruled not in ctx.verdict.qualifications:
        ctx.verdict.qualifications.append(overruled)


def single_agent_verdict(ctx: RunContext) -> None:
    """B0 has no Adjudicator: its own position becomes the verdict, citing its
    eligible evidence that matches the label, through the same validator."""
    _started(ctx, Stage.ADJUDICATION)
    pos = ctx.positions.get(AgentRole.SINGLE)
    if pos is None:
        ctx.inconclusive_reason = "single agent failed"
    else:
        stances = {
            VerdictLabel.SUPPORTED: {Stance.SUPPORTS},
            VerdictLabel.REFUTED: {Stance.REFUTES},
            VerdictLabel.CONFLICTING_EVIDENCE: {Stance.SUPPORTS, Stance.REFUTES},
            VerdictLabel.INSUFFICIENT_EVIDENCE: set(),
        }[pos.label]
        cites = [e.id for e in ctx.evidence() if e.eligible and e.stance in stances]
        v = Verdict(label=pos.label, citations=cites, uncertainty=pos.rationale,
                    qualifications=ctx.open_questions.get(AgentRole.SINGLE, []))
        rejected = _check_verdict(ctx, v)
        if rejected:
            ctx.inconclusive_reason = f"verdict citations did not resolve: {rejected}"
        else:
            ctx.verdict = v
    _finished(ctx, Stage.ADJUDICATION, "completed" if ctx.verdict else "no_valid_verdict")
