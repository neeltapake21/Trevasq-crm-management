import html
import json
import os
from typing import Dict, Any, List, Optional
import httpx
from sqlalchemy.orm import Session
from backend.app.core.config import settings
from backend.app.models.entities import PriorityProspect, CRMEvent


def _build_prospect_facts(prospect: PriorityProspect) -> List[str]:
    facts: List[str] = [f"Recipient Name: {prospect.full_name}"]
    if prospect.organization:
        facts.append(f"Organization: {prospect.organization}")
    if prospect.designation:
        facts.append(f"Role: {prospect.designation}")
    if prospect.industry:
        facts.append(f"Industry: {prospect.industry}")
    if prospect.interest_category:
        facts.append(f"Recorded Interest: {prospect.interest_category}")
    if prospect.specialization:
        facts.append(f"Specialization: {prospect.specialization}")
    facts.append(f"CRM Priority: {prospect.priority_level}")
    if prospect.interactions:
        latest = prospect.interactions[0]
        facts.append(f"Latest Recorded Interaction ({latest.interaction_type}): {latest.summary}")
    return facts


def _build_event_facts(event: CRMEvent) -> List[str]:
    facts = [
        f"Event Title: {event.title}",
        f"Event Date: {event.event_date.strftime('%B %d, %Y')}",
        f"Category: {event.category}",
        f"Description: {event.description}",
    ]
    if event.location:
        facts.append(f"Location: {event.location}")
    if event.verified_details_url:
        facts.append(f"Verified URL: {event.verified_details_url}")
    return facts


def _deterministic_synthesis(
    *,
    mode: str,
    objective: str,
    campaign_name: Optional[str],
    key_points: Optional[str],
    tone: str,
    cta_text: Optional[str],
    prospect: Optional[PriorityProspect] = None,
    event: Optional[CRMEvent] = None,
) -> Dict[str, Any]:
    """Generate clean, grounded email copy strictly from CRM-verified fields (zero fabrication)."""
    cta = cta_text or ("Learn More" if mode != "prospect" else "Schedule a Brief Conversation")
    tone_note = {
        "executive": "concise executive briefing",
        "technical": "technical deep dive",
        "warm": "warm collaborative outreach",
    }.get((tone or "professional").lower(), "professional update")

    if mode == "event" and event:
        facts = _build_event_facts(event)
        date_str = event.event_date.strftime("%B %d, %Y")
        loc_line = f" | Location: {html.escape(event.location)}" if event.location else ""
        link_block = (
            f'<p style="margin-top: 20px;"><a href="{html.escape(event.verified_details_url)}" '
            f'style="background:#0f172a;color:#ffffff;padding:10px 18px;border-radius:6px;text-decoration:none;font-weight:600;">'
            f'{html.escape(cta)}</a></p>'
            if event.verified_details_url
            else ""
        )
        subject = f"{event.title} ({date_str}) — TrevasQ Update"
        html_content = (
            f"<div style=\"font-family:Arial,sans-serif;max-width:640px;margin:0 auto;color:#0f172a;\">"
            f"<p>Hello {{{{first_name}}}},</p>"
            f"<p>We are pleased to share verified details about <strong>{html.escape(event.title)}</strong> "
            f"taking place on <strong>{date_str}</strong>{loc_line}.</p>"
            f"<p>{html.escape(event.description)}</p>"
            + (f"<p><strong>Key Highlights:</strong> {html.escape(key_points)}</p>" if key_points else "")
            + link_block
            + "<p style=\"margin-top:24px;color:#475569;font-size:13px;\">Warm regards,<br/>TrevasQ Team</p>"
            + "</div>"
        )
        text_content = (
            f"Hello {{{{first_name}}}},\n\n"
            f"Event: {event.title} ({date_str}){(' | ' + event.location) if event.location else ''}\n\n"
            f"{event.description}\n"
            + (f"\nHighlights: {key_points}\n" if key_points else "")
            + (f"\nDetails: {event.verified_details_url}\n" if event.verified_details_url else "")
            + "\nWarm regards,\nTrevasQ Team"
        )
        return {
            "subject": subject,
            "html_content": html_content,
            "text_content": text_content,
            "provider_used": "trevasq_grounded_synthesizer",
            "grounded_facts": facts,
        }

    if mode == "prospect" and prospect:
        facts = _build_prospect_facts(prospect)
        org_part = f" at {prospect.organization}" if prospect.organization else ""
        interest_part = prospect.interest_category or "post-quantum security and TrevasQ initiatives"
        spec_clause = f" focused on {prospect.specialization}" if prospect.specialization else ""
        interaction_clause = ""
        if prospect.interactions:
            interaction_clause = (
                f"<p>Following up on our recorded note "
                f"(<em>{html.escape(prospect.interactions[0].summary)}</em>), we wanted to share an update aligned with your work.</p>"
            )
        subject = f"{interest_part}: Tailored update for {prospect.organization or prospect.full_name}"
        html_content = (
            f"<div style=\"font-family:Arial,sans-serif;max-width:640px;margin:0 auto;color:#0f172a;\">"
            f"<p>Hello {html.escape(prospect.full_name)},</p>"
            f"<p>Reaching out regarding your interest in <strong>{html.escape(interest_part)}</strong>{html.escape(org_part)}{html.escape(spec_clause)}.</p>"
            f"{interaction_clause}"
            f"<p>{html.escape(objective)}</p>"
            + (f"<p>{html.escape(key_points)}</p>" if key_points else "")
            + f"<p>Would you like to {html.escape(cta.lower())}?</p>"
            + "<p style=\"margin-top:20px;\">Best regards,<br/>TrevasQ Team</p></div>"
        )
        text_content = (
            f"Hello {prospect.full_name},\n\n"
            f"Reaching out regarding {interest_part}{org_part}{spec_clause}.\n\n"
            f"{objective}\n"
            + (f"{key_points}\n" if key_points else "")
            + f"\n{cta}\n\nBest regards,\nTrevasQ Team"
        )
        return {
            "subject": subject,
            "html_content": html_content,
            "text_content": text_content,
            "provider_used": "trevasq_grounded_synthesizer",
            "grounded_facts": facts,
        }

    # General Newsletter mode
    title = campaign_name or "TrevasQ Newsletter Update"
    facts = [f"Campaign Title: {title}", f"Objective: {objective}", f"Format: {tone_note}"]
    if key_points:
        facts.append(f"Highlights: {key_points}")
    subject = title
    html_content = (
        f"<div style=\"font-family:Arial,sans-serif;max-width:640px;margin:0 auto;color:#0f172a;\">"
        f"<p>Hello {{{{first_name}}}},</p>"
        f"<h2 style=\"color:#0f172a;margin-bottom:8px;\">{html.escape(title)}</h2>"
        f"<p>{html.escape(objective)}</p>"
        + (f"<p><strong>Key Takeaways:</strong> {html.escape(key_points)}</p>" if key_points else "")
        + (f"<p style=\"margin-top:16px;\"><strong>Next Step:</strong> {html.escape(cta)}</p>" if cta_text else "")
        + "<p style=\"margin-top:24px;color:#475569;font-size:13px;\">Best regards,<br/>TrevasQ Team</p>"
        + "</div>"
    )
    text_content = (
        f"Hello {{{{first_name}}}},\n\n"
        f"{title}\n\n{objective}\n"
        + (f"\nKey Takeaways: {key_points}\n" if key_points else "")
        + "\nBest regards,\nTrevasQ Team"
    )
    return {
        "subject": subject,
        "html_content": html_content,
        "text_content": text_content,
        "provider_used": "trevasq_grounded_synthesizer",
        "grounded_facts": facts,
    }


def generate_grounded_email_draft(
    db: Session,
    *,
    mode: str,
    objective: str,
    campaign_name: Optional[str] = None,
    key_points: Optional[str] = None,
    tone: str = "professional",
    cta_text: Optional[str] = None,
    prospect_id: Optional[int] = None,
    event_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Generate email subject/HTML/text using backend LLM key if configured, else grounded deterministic synthesis."""
    prospect = db.query(PriorityProspect).filter(PriorityProspect.id == prospect_id).first() if prospect_id else None
    event = db.query(CRMEvent).filter(CRMEvent.id == event_id).first() if event_id else None

    fallback = _deterministic_synthesis(
        mode=mode,
        objective=objective,
        campaign_name=campaign_name,
        key_points=key_points,
        tone=tone,
        cta_text=cta_text,
        prospect=prospect,
        event=event,
    )

    if os.environ.get("TESTING") == "true":
        return fallback

    gemini_key = getattr(settings, "GEMINI_API_KEY", None) or os.environ.get("GEMINI_API_KEY")
    openai_key = getattr(settings, "OPENAI_API_KEY", None) or os.environ.get("OPENAI_API_KEY")

    if not gemini_key and not openai_key:
        return fallback

    facts_text = "\n".join(f"- {f}" for f in fallback["grounded_facts"])
    prompt = (
        "You are an enterprise communication assistant for TrevasQ (quantum cybersecurity & technology).\n"
        "STRICT RULE: Use ONLY the verified CRM facts below. Do NOT invent claims, dates, personal interests, or past conversations.\n"
        f"Mode: {mode}\nTone: {tone}\nObjective: {objective}\nKey points: {key_points or 'None'}\n"
        f"CTA: {cta_text or 'Standard professional closing'}\n"
        f"Verified Facts:\n{facts_text}\n\n"
        "Return strict JSON with keys: subject, html_content, text_content. "
        "Keep {{first_name}} merge tag for newsletter/event greetings."
    )

    try:
        if gemini_key:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}"
            resp = httpx.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
                timeout=15.0,
            )
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
                if parsed.get("subject") and parsed.get("html_content"):
                    return {
                        "subject": parsed["subject"],
                        "html_content": parsed["html_content"],
                        "text_content": parsed.get("text_content") or fallback["text_content"],
                        "provider_used": "gemini_api",
                        "grounded_facts": fallback["grounded_facts"],
                    }

        if openai_key:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=15.0,
            )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"]
                parsed = json.loads(text)
                if parsed.get("subject") and parsed.get("html_content"):
                    return {
                        "subject": parsed["subject"],
                        "html_content": parsed["html_content"],
                        "text_content": parsed.get("text_content") or fallback["text_content"],
                        "provider_used": "openai_api",
                        "grounded_facts": fallback["grounded_facts"],
                    }
    except Exception:
        pass

    return fallback
