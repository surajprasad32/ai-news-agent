"""Steps 8 & 9: Final report (Helium), Critic (Flash), sentence stripping, Markdown & safe HTML."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from news_agent.models import (
    CheckedStory,
    CriticIssue,
    CriticResponseLLM,
    FinalReportLLM,
    ReportStoryEntry,
    StoryCluster,
)
from news_agent.summarizer import numbers_in
from news_agent.security import (
    HTML_CSP,
    UNTRUSTED_SYSTEM_NOTICE,
    escape_html,
    mask_secrets,
    sanitize_href,
)

logger = logging.getLogger("news_agent.reporter")

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

_STATUS_BADGE_COLORS = {
    "CONFIRMED": ("#0f5132", "#d1e7dd"),
    "COMPANY CLAIM": ("#664d03", "#fff3cd"),
    "RESEARCH CLAIM": ("#3d1f6e", "#e6dcf7"),
    "NOT CONFIRMED YET": ("#41464b", "#e2e3e5"),
    "DISPUTED": ("#842029", "#f8d7da"),
    "UNCHECKED": ("#055160", "#cff4fc"),
}


def build_top_three(story_ids: list[str], checked: list[CheckedStory]) -> list[str]:
    """Label and headline come from checked data. The model may only choose which stories to show."""
    by_id = {s.story_id: s for s in checked}
    chosen = [by_id[i] for i in dict.fromkeys(story_ids) if i in by_id][:3]
    chosen += [s for s in checked if s not in chosen][: 3 - len(chosen)]
    return [f"[{s.status}] {s.headline}" for s in chosen]


def _drop_new_numbers(text: str, cs: CheckedStory) -> str:
    """Remove sentences with a number that the checked data does not contain."""
    known = " ".join(
        [
            cs.headline, cs.original_headline, cs.summary, cs.why_it_matters, cs.what_is_unknown, cs.conflict_summary,
            *(c.claim for c in cs.claims), *(c.supporting_quote for c in cs.claims),
            *(d.details for d in cs.differences),
        ]
    )
    allowed = numbers_in(known)
    return " ".join(t for t in _SENTENCE_SPLIT_RE.split((text or "").strip()) if numbers_in(t) <= allowed)


def build_fallback_report(checked: list[CheckedStory]) -> FinalReportLLM:
    """Deterministic fallback report built straight from checked data (zero added facts)."""
    main_entries: list[ReportStoryEntry] = []
    unconf_entries: list[ReportStoryEntry] = []
    for s in checked:
        entry = ReportStoryEntry(
            story_id=s.story_id,
            headline=s.headline,
            status=s.status,
            summary=s.summary,
            why_it_matters=s.why_it_matters or "Not stated in source.",
            what_is_unknown=s.what_is_unknown or s.status_reason,
            conflict_details=s.conflict_summary,
        )
        if s.status in ("NOT CONFIRMED YET", "DISPUTED", "UNCHECKED"):
            unconf_entries.append(entry)
        else:
            main_entries.append(entry)

    top3 = build_top_three([], checked)
    return FinalReportLLM(
        top_three_one_liners=top3,
        main_stories=main_entries,
        unconfirmed_or_disputed=unconf_entries,
        notes="" if checked else "Little or no new AI news matched this run window.",
    )


def _enforce_code_fields(report: FinalReportLLM, checked_by_id: dict[str, CheckedStory]) -> FinalReportLLM:
    """Guarantee status labels and corrected headlines always match the code-verified data."""
    new_main: list[ReportStoryEntry] = []
    new_unconf: list[ReportStoryEntry] = []
    seen_ids: set[str] = set()

    for entry in [*report.main_stories, *report.unconfirmed_or_disputed]:
        cs = checked_by_id.get(entry.story_id)
        if cs is None or entry.story_id in seen_ids:
            continue
        seen_ids.add(entry.story_id)
        fixed = entry.model_copy(
            update={
                "headline": cs.headline,
                "status": cs.status,
                "conflict_details": cs.conflict_summary,
                "summary": _drop_new_numbers(entry.summary, cs) or cs.summary,
                "why_it_matters": _drop_new_numbers(entry.why_it_matters, cs) if cs.why_it_matters else "",
                "what_is_unknown": _drop_new_numbers(entry.what_is_unknown, cs),
            }
        )
        if cs.status in ("NOT CONFIRMED YET", "DISPUTED", "UNCHECKED"):
            new_unconf.append(fixed)
        else:
            new_main.append(fixed)

    # Ensure no checked story was accidentally omitted by the LLM.
    for sid, cs in checked_by_id.items():
        if sid not in seen_ids:
            fallback = ReportStoryEntry(
                story_id=cs.story_id,
                headline=cs.headline,
                status=cs.status,
                summary=cs.summary,
                why_it_matters=cs.why_it_matters or "Not stated in source.",
                what_is_unknown=cs.what_is_unknown or cs.status_reason,
                conflict_details=cs.conflict_summary,
            )
            if cs.status in ("NOT CONFIRMED YET", "DISPUTED", "UNCHECKED"):
                new_unconf.append(fallback)
            else:
                new_main.append(fallback)

    return report.model_copy(
        update={
            "top_three_one_liners": build_top_three(report.top_story_ids, list(checked_by_id.values())),
            "main_stories": new_main,
            "unconfirmed_or_disputed": new_unconf,
            "notes": "",
        }
    )


def strip_flagged_sentences(report: FinalReportLLM, issues: list[CriticIssue]) -> tuple[FinalReportLLM, int]:
    """Remove any sentences that remained flagged after the single correction pass."""
    flagged_norms = [iss.sentence.strip().lower() for iss in issues if len(iss.sentence.strip()) >= 8]
    if not flagged_norms:
        return report, 0

    removed_count = 0

    def _clean_text(text: str) -> str:
        nonlocal removed_count
        if not text:
            return text
        sentences = _SENTENCE_SPLIT_RE.split(text.strip())
        kept: list[str] = []
        for sent in sentences:
            low = sent.strip().lower()
            if any(flag in low or low in flag for flag in flagged_norms if len(low) >= 8):
                removed_count += 1
                continue
            kept.append(sent)
        return " ".join(kept).strip()

    def _clean_entry(entry: ReportStoryEntry) -> ReportStoryEntry:
        return entry.model_copy(
            update={
                "summary": _clean_text(entry.summary),
                "why_it_matters": _clean_text(entry.why_it_matters),
                "what_is_unknown": _clean_text(entry.what_is_unknown),
            }
        )

    cleaned_top3 = [
        line
        for line in report.top_three_one_liners
        if not any(flag in line.lower() for flag in flagged_norms)
    ]
    removed_count += len(report.top_three_one_liners) - len(cleaned_top3)

    updated = report.model_copy(
        update={
            "top_three_one_liners": cleaned_top3,
            "main_stories": [_clean_entry(e) for e in report.main_stories],
            "unconfirmed_or_disputed": [_clean_entry(e) for e in report.unconfirmed_or_disputed],
            "notes": _clean_text(report.notes),
        }
    )
    return updated, removed_count


def generate_and_critique_report(
    checked: list[CheckedStory],
    client: Any,
    *,
    report_language: str = "English",
    errors: list[str],
) -> tuple[FinalReportLLM, list[str]]:
    """Step 8 (Helium) + Step 9 (Flash critic) + max 1 Helium fix + code sentence strip."""
    if not checked:
        return build_fallback_report([]), []

    checked_by_id = {s.story_id: s for s in checked}
    checked_json = json.dumps(
        [
            {
                "story_id": s.story_id,
                "headline": s.headline,
                "status": s.status,
                "status_reason": s.status_reason,
                "summary": s.summary,
                "why_it_matters": s.why_it_matters,
                "what_is_unknown": s.what_is_unknown,
                "conflict_summary": s.conflict_summary,
                "differences": [d.model_dump() for d in s.differences],
                "verified_claims": [c.claim for c in s.claims],
            }
            for s in checked
        ],
        ensure_ascii=False,
        indent=2,
    )

    # The critic compares against claims with their word-for-word quotes, not against another model's summary.
    evidence_json = json.dumps(
        [
            {
                "story_id": s.story_id,
                "headline": s.headline,
                "status": s.status,
                "claims_with_quotes": [{"claim": c.claim, "quote": c.supporting_quote} for c in s.claims],
                "conflict_summary": s.conflict_summary,
                "differences": [d.model_dump() for d in s.differences],
            }
            for s in checked
        ],
        ensure_ascii=False,
        indent=2,
    )

    draft_prompt = (
        f"Write the entire report in {report_language}.\n"
        "You are writing a concise, accurate AI news briefing using ONLY the checked data below.\n"
        "RULES:\n"
        "- Add NO new facts, numbers, opinions, or outside context.\n"
        "- Always use the exact `headline` (already corrected) and exact `status` label from the data.\n"
        "- Put `CONFIRMED`, `COMPANY CLAIM` and `RESEARCH CLAIM` stories in `main_stories`.\n"
        "- Put `NOT CONFIRMED YET`, `DISPUTED`, and `UNCHECKED` stories in `unconfirmed_or_disputed`.\n"
        "- In `top_story_ids` list the story_id of the 3 most important stories. Leave `top_three_one_liners` "
        "and `notes` empty.\n"
        "- If there are few stories, keep the report short. Never pad it.\n\n"
        f"CHECKED_DATA:\n{checked_json}"
    )

    try:
        report: FinalReportLLM = client.generate_structured(
            role="report",
            prompt=draft_prompt,
            response_model=FinalReportLLM,
            system_instruction=(
                f"{UNTRUSTED_SYSTEM_NOTICE}\n"
                "You are an editor who never adds facts beyond the verified briefing JSON."
            ),
        )
    except Exception as exc:
        msg = f"Final report model call failed (using deterministic fallback report): {type(exc).__name__}: {exc}"
        logger.warning(msg)
        errors.append(msg)
        return build_fallback_report(checked), ["Final report model failed; deterministic report rendered directly from checked data."]

    report = _enforce_code_fields(report, checked_by_id)
    critic_notes: list[str] = []

    def _run_critic(candidate: FinalReportLLM) -> CriticResponseLLM | None:
        critic_prompt = (
            "Compare the DRAFT REPORT against the EVIDENCE. Only the claims and quotes in EVIDENCE are true.\n"
            "List EVERY sentence that is:\n"
            "- unsupported by the evidence\n"
            "- exaggerated beyond the evidence\n"
            "- introduces a new fact that is not in the evidence\n"
            "Copy each flagged sentence exactly. Do not flag statements that something is unknown.\n"
            "- mismatches the corrected headline\n"
            "If there are no problems, set passed=true and issues=[].\n\n"
            f"EVIDENCE:\n{evidence_json}\n\n"
            f"DRAFT_REPORT:\n{candidate.model_dump_json(indent=2)}"
        )
        try:
            return client.generate_structured(
                role="critic",
                prompt=critic_prompt,
                response_model=CriticResponseLLM,
                system_instruction="You are a strict fact-check critic. Flag every unsupported or exaggerated sentence.",
            )
        except Exception as exc:
            msg = f"Critic pass failed: {type(exc).__name__}: {exc}"
            logger.warning(msg)
            errors.append(msg)
            return None

    first_review = _run_critic(report)
    if first_review is None:
        critic_notes.append("Critic did not run, so the report was built directly from checked data.")
        return build_fallback_report(checked), critic_notes

    if not first_review.passed and first_review.issues:
        issues_json = json.dumps([i.model_dump() for i in first_review.issues], ensure_ascii=False, indent=2)
        fix_prompt = (
            f"Revise the report in {report_language} to fix ALL critic issues below.\n"
            "Use ONLY CHECKED_DATA. Do not invent facts.\n\n"
            f"CHECKED_DATA:\n{checked_json}\n\n"
            f"PREVIOUS_DRAFT:\n{report.model_dump_json(indent=2)}\n\n"
            f"CRITIC_ISSUES:\n{issues_json}"
        )
        try:
            revised: FinalReportLLM = client.generate_structured(
                role="report",
                prompt=fix_prompt,
                response_model=FinalReportLLM,
                system_instruction="Fix every cited issue strictly using CHECKED_DATA only.",
            )
            report = _enforce_code_fields(revised, checked_by_id)
            critic_notes.append(f"Critic flagged {len(first_review.issues)} issue(s); regenerated once.")
        except Exception as exc:
            msg = f"Report revision after critic failed: {type(exc).__name__}: {exc}"
            logger.warning(msg)
            errors.append(msg)
            # Still strip the sentences flagged in the first review.
            report, removed = strip_flagged_sentences(report, first_review.issues)
            critic_notes.append(f"Revision failed; removed {removed} flagged sentence(s) in code.")
            return report, critic_notes

        # Check remaining issues via critic once? Prompt specifies:
        # "If there are problems, ask Helium for one corrected version. If problems remain, remove those sentences in code."
        second_review = _run_critic(report)
        if second_review is None:
            critic_notes.append("Second critic pass failed, so the report was built directly from checked data.")
            return build_fallback_report(checked), critic_notes
        if (not second_review.passed) and second_review.issues:
            report, removed = strip_flagged_sentences(report, second_review.issues)
            critic_notes.append(f"Removed {removed} sentence(s) in code that remained flagged after correction.")
    else:
        critic_notes.append("Critic passed with no flagged sentences.")

    return report, critic_notes


def render_markdown_report(
    report: FinalReportLLM,
    checked: list[CheckedStory],
    also_seen: list[StoryCluster],
    *,
    run_label: str,
    generated_at: datetime,
    sources_checked: int,
    stories_found: int,
    stories_rejected: int,
    stories_restored: int,
    api_calls: dict[str, int],
    errors: list[str],
    critic_notes: list[str],
    fallback_notes: list[str],
    report_language: str = "English",
    second_source_count: int | None = None,
) -> str:
    checked_by_id = {s.story_id: s for s in checked}
    lines: list[str] = [
        f"# AI News Digest — {run_label}",
        "",
        f"*Generated: {generated_at.strftime('%Y-%m-%d %H:%M %Z')} | Language: {report_language}*",
        "",
        "## 1. Top 3",
        "",
    ]
    if report.top_three_one_liners:
        for item in report.top_three_one_liners[:3]:
            lines.append(f"- {item}")
    else:
        lines.append("- Little or no new AI news in this window.")

    def _emit_entries(entries: list[ReportStoryEntry]) -> None:
        if not entries:
            lines.append("_None in this run._")
            lines.append("")
            return
        for entry in entries:
            cs = checked_by_id.get(entry.story_id)
            lines.append(f"### [{entry.status}] {entry.headline}")
            if cs and cs.status_reason and entry.status != "DISPUTED":
                lines.append(f"_{cs.status_reason}_")
            if cs and cs.headline_corrected:
                lines.append(f"_Original headline (corrected for accuracy): {cs.original_headline}_")
            if cs and cs.partial_text:
                lines.append("_Note: Only partial article text was available for this story._")
            lines.append("")
            lines.append(entry.summary or "_No summary text remained after fact-check filtering._")
            lines.append("")
            if entry.conflict_details:
                lines.append(f"**Conflicting reports:** {entry.conflict_details}")
                lines.append("")
            if cs and cs.differences:
                diffs = "; ".join(f"{d.field}: {d.details}" for d in cs.differences if d.field or d.details)
                if diffs:
                    lines.append(f"**Differences between sources:** {diffs}")
                    lines.append("")
            lines.append(f"**Why it matters:** {entry.why_it_matters or 'Not stated in source.'}")
            lines.append(f"**What is still unknown:** {entry.what_is_unknown or 'Not stated.'}")
            if cs and cs.source_urls:
                lines.append("**Sources:**")
                for src in cs.source_urls:
                    href = src.get("url", "")
                    if href.startswith(("http://", "https://")):
                        lines.append(f"- [{src.get('source_name', 'Source')} ({src.get('source_type', 'news')})]({href})")
            lines.append("")

    lines.extend(["", "## 2. Main Stories", ""])
    _emit_entries(report.main_stories)

    lines.extend(["## 3. Not Confirmed Yet & Disputed", ""])
    _emit_entries(report.unconfirmed_or_disputed)

    lines.extend(["## 4. Also Seen", ""])
    if also_seen:
        for s in also_seen:
            url = s.lead_article.normalized_url
            if url.startswith(("http://", "https://")):
                lines.append(
                    f"- [{s.canonical_title}]({url}) — {s.lead_article.source_name} ({s.independent_source_count} source(s))"
                )
    else:
        lines.append("_No additional stories._")

    lines.extend(["", "## 5. Run Details", ""])
    lines.append(f"- Sources checked: {sources_checked}")
    lines.append(f"- Stories found (after dedup/grouping): {stories_found}")
    lines.append(f"- Rejected by filter: {stories_rejected}")
    if second_source_count is not None:
        lines.append(f"- Main stories with a second independent source: {second_source_count} of {len(checked)}")
    lines.append(f"- Restored by second look: {stories_restored}")
    if api_calls:
        calls_str = ", ".join(f"`{k}`: {v}" for k, v in sorted(api_calls.items()))
        lines.append(f"- API calls per model: {calls_str}")
    else:
        lines.append("- API calls per model: none")
    for note in critic_notes:
        lines.append(f"- Critic: {note}")
    for note in fallback_notes:
        lines.append(f"- Quota fallback: {note}")
    if errors:
        lines.append("- Errors:")
        for err in errors:
            lines.append(f"  - {mask_secrets(err)}")
    else:
        lines.append("- Errors: none")

    if report.notes:
        lines.extend(["", f"_{report.notes}_"])

    return mask_secrets("\n".join(lines).rstrip() + "\n")


def render_html_report(
    report: FinalReportLLM,
    checked: list[CheckedStory],
    also_seen: list[StoryCluster],
    *,
    run_label: str,
    generated_at: datetime,
    sources_checked: int,
    stories_found: int,
    stories_rejected: int,
    stories_restored: int,
    api_calls: dict[str, int],
    errors: list[str],
    critic_notes: list[str],
    fallback_notes: list[str],
    report_language: str = "English",
    second_source_count: int | None = None,
) -> str:
    """Render a clean, self-contained HTML report with strict escaping, http/https-only links, and CSP."""
    checked_by_id = {s.story_id: s for s in checked}

    def _badge(status: str) -> str:
        fg, bg = _STATUS_BADGE_COLORS.get(status, ("#333", "#eee"))
        return f'<span class="badge" style="color:{fg};background:{bg};">{escape_html(status)}</span>'

    def _render_card(entry: ReportStoryEntry) -> str:
        cs = checked_by_id.get(entry.story_id)
        notes_html = ""
        if cs and cs.status_reason and entry.status != "DISPUTED":
            notes_html += f'<p class="meta">{escape_html(cs.status_reason)}</p>'
        if cs and cs.headline_corrected:
            notes_html += (
                f'<p class="meta">Original headline (corrected): {escape_html(cs.original_headline)}</p>'
            )
        if cs and cs.partial_text:
            notes_html += '<p class="meta">Note: Only partial article text was available.</p>'

        conflict_html = ""
        if entry.conflict_details:
            conflict_html = (
                f'<p class="conflict"><strong>Conflicting reports:</strong> {escape_html(entry.conflict_details)}</p>'
            )
        diff_html = ""
        if cs and cs.differences:
            items = "".join(
                f"<li><strong>{escape_html(d.field)}:</strong> {escape_html(d.details)}</li>"
                for d in cs.differences
                if d.field or d.details
            )
            if items:
                diff_html = f'<div class="diffs"><strong>Differences between sources:</strong><ul>{items}</ul></div>'

        sources_html = ""
        if cs and cs.source_urls:
            links = []
            for src in cs.source_urls:
                href = sanitize_href(src.get("url", ""))
                if not href:
                    continue
                label = f"{src.get('source_name', 'Source')} ({src.get('source_type', 'news')})"
                links.append(f'<li><a href="{href}" rel="noopener noreferrer" target="_blank">{escape_html(label)}</a></li>')
            if links:
                sources_html = f'<div class="sources"><strong>Sources:</strong><ul>{"".join(links)}</ul></div>'

        summary_text = entry.summary or "No summary text remained after fact-check filtering."
        return f"""
        <article class="story">
          <div class="story-header">{_badge(entry.status)}<h3>{escape_html(entry.headline)}</h3></div>
          {notes_html}
          <p>{escape_html(summary_text)}</p>
          {conflict_html}
          {diff_html}
          <p><strong>Why it matters:</strong> {escape_html(entry.why_it_matters or "Not stated in source.")}</p>
          <p><strong>What is still unknown:</strong> {escape_html(entry.what_is_unknown or "Not stated.")}</p>
          {sources_html}
        </article>
        """

    top3_html = "".join(f"<li>{escape_html(item)}</li>" for item in report.top_three_one_liners[:3])
    if not top3_html:
        top3_html = "<li>Little or no new AI news in this window.</li>"

    main_html = "".join(_render_card(e) for e in report.main_stories) or "<p class='meta'>None in this run.</p>"
    unconf_html = "".join(_render_card(e) for e in report.unconfirmed_or_disputed) or "<p class='meta'>None in this run.</p>"

    also_items = []
    for s in also_seen:
        href = sanitize_href(s.lead_article.normalized_url)
        if not href:
            continue
        also_items.append(
            f'<li><a href="{href}" rel="noopener noreferrer" target="_blank">{escape_html(s.canonical_title)}</a> '
            f'— {escape_html(s.lead_article.source_name)} ({s.independent_source_count} source(s))</li>'
        )
    also_html = f"<ul>{''.join(also_items)}</ul>" if also_items else "<p class='meta'>No additional stories.</p>"

    calls_html = (
        ", ".join(f"<code>{escape_html(k)}</code>: {v}" for k, v in sorted(api_calls.items()))
        if api_calls
        else "none"
    )
    second_html = (
        f"<li>Main stories with a second independent source: {second_source_count} of {len(checked)}</li>"
        if second_source_count is not None
        else ""
    )
    critic_html = "".join(f"<li>Critic: {escape_html(n)}</li>" for n in critic_notes)
    fallback_html = "".join(f"<li>Quota fallback: {escape_html(n)}</li>" for n in fallback_notes)
    if errors:
        err_li = "".join(f"<li>{escape_html(mask_secrets(e))}</li>" for e in errors)
        errors_html = f"<li>Errors:<ul>{err_li}</ul></li>"
    else:
        errors_html = "<li>Errors: none</li>"

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="{HTML_CSP}">
  <title>AI News Digest — {escape_html(run_label)}</title>
  <style>
    :root {{ color-scheme: light dark; }}
    body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; line-height: 1.55; max-width: 860px; margin: 2rem auto; padding: 0 1.25rem; color: #1b1f23; background: #fafbfc; }}
    header {{ border-bottom: 2px solid #d0d7de; padding-bottom: 1rem; margin-bottom: 1.5rem; }}
    h1 {{ margin: 0 0 0.25rem 0; font-size: 1.75rem; }}
    h2 {{ margin-top: 2rem; border-bottom: 1px solid #d8dee4; padding-bottom: 0.35rem; font-size: 1.25rem; }}
    h3 {{ margin: 0.25rem 0; font-size: 1.1rem; display: inline; }}
    .meta {{ color: #57606a; font-size: 0.9rem; margin: 0.25rem 0; }}
    .story {{ background: #fff; border: 1px solid #d0d7de; border-radius: 8px; padding: 1rem 1.2rem; margin-bottom: 1rem; }}
    .story-header {{ display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem; }}
    .badge {{ display: inline-block; padding: 0.15rem 0.5rem; border-radius: 999px; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.03em; }}
    .conflict {{ background: #fff5f5; border-left: 3px solid #cf222e; padding: 0.5rem 0.75rem; }}
    .diffs {{ background: #f6f8fa; padding: 0.5rem 0.75rem; border-radius: 4px; font-size: 0.92rem; }}
    a {{ color: #0969da; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    code {{ background: #eff1f3; padding: 0.1rem 0.3rem; border-radius: 4px; font-size: 0.88rem; }}
    @media (prefers-color-scheme: dark) {{
      body {{ color: #e6edf3; background: #0d1117; }}
      .story {{ background: #161b22; border-color: #30363d; }}
      .meta {{ color: #8b949e; }}
      .conflict {{ background: #2d1418; }}
      .diffs {{ background: #21262d; }}
      code {{ background: #21262d; }}
      a {{ color: #58a6ff; }}
      header, h2 {{ border-color: #30363d; }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>AI News Digest — {escape_html(run_label)}</h1>
    <p class="meta">Generated: {escape_html(generated_at.strftime('%Y-%m-%d %H:%M %Z'))} | Language: {escape_html(report_language)}</p>
  </header>
  <section>
    <h2>1. Top 3</h2>
    <ul>{top3_html}</ul>
  </section>
  <section>
    <h2>2. Main Stories</h2>
    {main_html}
  </section>
  <section>
    <h2>3. Not Confirmed Yet &amp; Disputed</h2>
    {unconf_html}
  </section>
  <section>
    <h2>4. Also Seen</h2>
    {also_html}
  </section>
  <section>
    <h2>5. Run Details</h2>
    <ul>
      <li>Sources checked: {sources_checked}</li>
      <li>Stories found (after dedup/grouping): {stories_found}</li>
      <li>Rejected by filter: {stories_rejected}</li>
      {second_html}
      <li>Restored by second look: {stories_restored}</li>
      <li>API calls per model: {calls_html}</li>
      {critic_html}
      {fallback_html}
      {errors_html}
    </ul>
  </section>
</body>
</html>
"""
    return mask_secrets(html_doc)


def write_report_files(
    reports_dir: Path,
    base_name: str,
    markdown_text: str,
    html_text: str,
) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    # Prevent path traversal via base_name.
    safe_base = re.sub(r"[^A-Za-z0-9_\-]", "_", base_name)
    md_path = reports_dir / f"{safe_base}.md"
    html_path = reports_dir / f"{safe_base}.html"
    md_path.write_text(markdown_text, encoding="utf-8")
    html_path.write_text(html_text, encoding="utf-8")
    return md_path, html_path


def _https(url: str) -> str:
    return url if url.startswith(("https://", "http://")) else ""


def write_reader_data(
    reports_dir: Path,
    base_name: str,
    report: FinalReportLLM,
    checked: list[CheckedStory],
    also_seen: list[StoryCluster],
    *,
    date: str,
    slot: str,
    generated_at: datetime,
    sources_checked: int,
    stories_found: int,
    errors: list[str],
) -> Path:
    """Save the same report as JSON for the reader page. All text is shown there as plain text only."""
    by_id = {s.story_id: s for s in checked}
    top = {line: i for i, line in enumerate(report.top_three_one_liners)}
    stories = []
    for entry in [*report.main_stories, *report.unconfirmed_or_disputed]:
        cs = by_id.get(entry.story_id)
        if cs is None:
            continue
        stories.append(
            {
                "id": cs.story_id,
                "headline": entry.headline,
                "original_headline": cs.original_headline if cs.headline_corrected else "",
                "status": entry.status,
                "status_reason": cs.status_reason,
                "summary": entry.summary,
                "why": entry.why_it_matters,
                "unknown": entry.what_is_unknown,
                "conflict": entry.conflict_details,
                "differences": [f"{d.field}: {d.details}".strip(": ") for d in cs.differences],
                "partial": cs.partial_text,
                "top": top.get(f"[{entry.status}] {entry.headline}", -1) + 1,
                "quotes": [{"claim": c.claim, "quote": c.supporting_quote[:300]} for c in cs.claims[:5]],
                "sources": [
                    {"name": s["source_name"], "url": _https(s["url"])} for s in cs.source_urls if _https(s["url"])
                ],
            }
        )
    data = {
        "id": base_name,
        "date": date,
        "slot": slot,
        "generated_at": generated_at.isoformat(timespec="minutes"),
        "sources_checked": sources_checked,
        "stories_found": stories_found,
        "stories": stories,
        "also": [
            {"title": s.canonical_title, "source": s.lead_article.source_name, "url": _https(s.lead_article.normalized_url)}
            for s in also_seen
        ],
        # Only a count: error texts are for the log, not for readers.
        "problems": len(errors),
    }
    safe_base = re.sub(r"[^A-Za-z0-9_\-]", "_", base_name)
    path = reports_dir / f"{safe_base}.json"
    path.write_text(mask_secrets(json.dumps(data, ensure_ascii=False, indent=1)), encoding="utf-8")
    return path


def rebuild_reader_index(reports_dir: Path, *, keep: int = 400) -> Path:
    """List all saved reports, newest first, for the reader page."""
    order = {"morning": 0, "afternoon": 1, "evening": 2}
    entries = []
    for file in reports_dir.glob("*.json"):
        if file.name == "index.json":
            continue
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            entries.append(
                {k: data[k] for k in ("id", "date", "slot", "generated_at")}
                | {"file": file.name, "stories": len(data["stories"]), "top": next((s["headline"] for s in data["stories"] if s["top"] == 1), "")}
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("Skipped unreadable report file %s: %s", file.name, type(exc).__name__)
    entries.sort(key=lambda e: (e["date"], order.get(e["slot"].split("-")[0], 3), e["generated_at"]), reverse=True)
    path = reports_dir / "index.json"
    path.write_text(json.dumps({"reports": entries[:keep]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
