"""Branded email templates. Email clients ignore stylesheets and most layout CSS, so these are table
layouts with inline styles in the site's monochrome palette (ink #0a1016 on paper #f3f5f7, taupe
#74808b for secondary text), a bulletproof button, and a plain-text part with the same content."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

INK, PAPER, CARD, TAUPE, LINE = "#0a1016", "#f3f5f7", "#ffffff", "#74808b", "#e3e7eb"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
SERIF = "Georgia,'Times New Roman',serif"


@dataclass(frozen=True)
class Email:
    subject: str
    text: str
    html: str


TITLES = {
    "batch_screen": "Screening finished", "generation": "Generation finished", "docking": "Docking finished", "training": "Training finished",
    "render": "Your render is ready", "retrosynthesis": "Synthesis routes are ready", "report": "Your report is ready", "agent_run": "Your research campaign finished",
}  # fmt: skip


def _facts(kind: str, result: dict) -> list[tuple[str, str]]:
    """The two or three numbers worth seeing before opening the app."""
    r = result or {}
    pick = {
        "batch_screen": [("Molecules scored", "n_screened"), ("Passed your constraints", "n_passed")],
        "generation": [("Candidates", "n_candidates"), ("Passed your constraints", "n_passed"), ("Rounds", "rounds")],
        "docking": [("Best score (kcal/mol)", "best_score"), ("Poses", "n_poses")],
        "retrosynthesis": [("Routes found", "n_routes"), ("Best route score", "top_score")],
        "training": [("Epochs", "epochs"), ("Model version", "registry_version")],
    }.get(kind, [])
    out = []
    for label, key in pick:
        v = r.get(key)
        if v is None:
            continue
        out.append((label, f"{v:,.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else f"{v:,}" if isinstance(v, int) else str(v)))
    return out


def job_finished(kind: str, status: str, headline: str, result: dict, link: str, project: str | None = None) -> Email:
    ok = status == "succeeded"
    title = TITLES.get(kind, "Your job finished") if ok else f"Your {kind.replace('_', ' ')} job did not finish"
    facts = _facts(kind, result) if ok else []
    where = f" in {project}" if project else ""
    subject = f"{title}{where}" if ok else title

    text = "\n".join([title, "", headline, *(f"- {k}: {v}" for k, v in facts), "", f"Open it: {link}", "",
                      "You get these emails when a long job finishes. Turn them off in Account settings."])  # fmt: skip

    rows = "".join(
        f'<tr><td style="padding:10px 0;border-top:1px solid {LINE};font:14px/1.4 {FONT};color:{TAUPE}">{escape(k)}</td>'
        f'<td align="right" style="padding:10px 0;border-top:1px solid {LINE};font:600 15px/1.4 {FONT};color:{INK}">{escape(v)}</td></tr>'
        for k, v in facts
    )
    facts_html = f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:22px 0 4px">{rows}</table>' if rows else ""
    badge_bg, badge_fg, badge = (INK, PAPER, "Done") if ok else ("#f6e7e1", "#8a3b1e", "Stopped")
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light">
<title>{escape(subject)}</title></head>
<body style="margin:0;padding:0;background:{PAPER}">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">{escape(headline)}</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{PAPER}"><tr><td align="center" style="padding:32px 16px">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px">
    <tr><td style="padding:0 4px 18px;font:400 22px/1 {SERIF};letter-spacing:-0.02em;color:{INK}">EntangleBio</td></tr>
    <tr><td style="background:{CARD};border:1px solid {LINE};border-radius:18px;padding:32px 30px">
      <span style="display:inline-block;padding:4px 10px;border-radius:999px;background:{badge_bg};color:{badge_fg};font:600 11px/1 {FONT};letter-spacing:0.08em;text-transform:uppercase">{badge}</span>
      <h1 style="margin:18px 0 10px;font:400 28px/1.15 {SERIF};letter-spacing:-0.02em;color:{INK}">{escape(title)}</h1>
      {f'<p style="margin:0 0 4px;font:13px/1.4 {FONT};color:{TAUPE}">Project: {escape(project)}</p>' if project else ''}
      <p style="margin:12px 0 0;font:15px/1.6 {FONT};color:{INK}">{escape(headline)}</p>
      {facts_html}
      <table role="presentation" cellspacing="0" cellpadding="0" style="margin-top:26px"><tr><td style="border-radius:10px;background:{INK}">
        <a href="{escape(link, quote=True)}" style="display:inline-block;padding:13px 22px;font:600 13px/1 {FONT};letter-spacing:0.06em;text-transform:uppercase;color:{PAPER};text-decoration:none">Open in EntangleBio</a>
      </td></tr></table>
    </td></tr>
    <tr><td style="padding:18px 6px 0;font:12px/1.6 {FONT};color:{TAUPE}">
      You get these emails when a long job finishes. Turn them off in Account settings.<br>
      Predictions are screening aids, not clinical evidence.
    </td></tr>
  </table>
</td></tr></table>
</body></html>"""
    return Email(subject, text, html)
