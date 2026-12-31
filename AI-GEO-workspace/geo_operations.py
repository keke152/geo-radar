"""Join published content and question observations within one project snapshot."""
from datetime import datetime, timedelta
import json

from content_studio import (
    BEIJING, _facts, _fact_evidence, _facts_fingerprint, _platforms, _profile, _progress,
)
from geo_signals import build_signals
from geo_research import ResearchIndex
from visibility_compare import project_competitors
from geo_publications import publication_report
from storage import db


def _articles(conn, fingerprint):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='content_studio_articles'").fetchone():
        return
    for row in conn.execute("SELECT data FROM content_studio_articles ORDER BY updated_at DESC, rowid DESC"):
        article = json.loads(row["data"])
        platforms = article["platforms"]
        valid = {pid for pid, approval in article["approvals"].items() if approval.get("facts_hash") == fingerprint}
        publications = article["publications"]
        states = {pid: post.get("state") for pid, post in publications.items()}
        progress = _progress(platforms, article["artifacts"], valid, article["plans"], states)
        # Drop long copy, prompt text and publication snapshots before retaining rows.
        for post in publications.values():
            post.pop("snapshot", None)
        yield {key: article[key] for key in ("id", "title", "query", "platforms", "plans", "publications")} | {
            "progress": progress, "approvals": dict.fromkeys(valid, True),
            "subquestions": [line.removeprefix("子问句 · ").strip()
                             for line in article.get("brief", "").splitlines()
                             if line.startswith("子问句 · ")][:4],
        }


def operations(days):
    """The sample window uses Beijing calendar days. Editorial work is a live backlog."""
    today = datetime.now(BEIJING).date()
    start = (today - timedelta(days=days - 1)).isoformat()
    with db() as conn:
        conn.execute("BEGIN")
        facts = _facts(conn)
        profile = _profile(conn)
        articles = list(_articles(conn, _facts_fingerprint(facts)))
        peers, conflict = project_competitors(conn, profile)
        tasks = [dict(row) for row in conn.execute(
            """SELECT id,platform,channel,mode,keyword,prompt,status,answer,metrics,reviewed,sent_at,created_at
               FROM tasks WHERE deleted_at IS NULL AND channel='web' AND status='completed'
               AND reviewed=1 AND trim(answer)<>''
               AND date(coalesce(nullif(sent_at,''),created_at),'+8 hours') BETWEEN ? AND ?""",
            (start, today.isoformat()),
        )]
    # The workbench filters and paginates all question summaries locally.
    research = ResearchIndex(profile, peers, conflict)
    signals = build_signals(tasks, profile, days=days, today=today, limit=None,
                            observe=research.observe, named_terms=research.named_terms)
    publication = publication_report(articles, tasks, days=days, today=today)
    by_question = {}
    for item in articles:
        if item["query"].strip():
            by_question.setdefault(item["query"].strip(), item["id"])
    # Prefer an article dedicated to this question, then the latest related brief.
    for item in articles:
        for question in item["subquestions"]:
            if question:
                by_question.setdefault(question, item["id"])
    for row in signals["opportunities"] + signals["directed"]:
        row["article_id"] = by_question.get(row["keyword"].strip())
    pipeline = {}
    for code in ("draft", "review", "ready", "published"):
        rows = [a for a in articles if a["progress"]["status"] == code]
        pipeline[code] = {"count": len(rows), "items": [
            {"id": a["id"], "title": a["title"], "step": a["progress"]["next_step"],
             "platform": a["progress"]["next_platform"]} for a in rows[:8]
        ]}
    return {
        "brand": profile.get("brand_name") or profile.get("company_name") or "",
        "business": profile.get("business") or "",
        "has_facts": _fact_evidence(facts),
        "platforms": {key: item["name"] for key, item in _platforms().items()},
        "research": research.result(by_question),
        "signals": signals, "publication": publication, "pipeline": pipeline,
    }
