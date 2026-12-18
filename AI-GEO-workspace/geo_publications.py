"""Project-local publication follow-up. A URL occurrence does not imply a citation."""

from bisect import bisect_left
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import parse_qsl, urlsplit


BEIJING = timezone(timedelta(hours=8))
METRICS = {"views", "impressions", "reads", "likes", "saves", "comments", "followers", "indexed"}
URL = re.compile(r"""(?<![a-z0-9./=_-])https?://[^\s<>"'《》【】「」『』，。！？；、（）\]]+""", re.I | re.ASCII)
SECRET = re.compile(r"(?:^|[?&;])(?:password|token|access_token|api_key|access_key|auth|secret)=", re.I)


def _timestamp(value, zone):
    if not isinstance(value, str) or "T" not in value or len(value) > 45:
        return None
    try:
        stamp = datetime.fromisoformat(value)
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=zone)).astimezone(BEIJING)
    except (ValueError, OverflowError):
        return None


def _link_key(url):
    """Keep article IDs, paths, schemes, hash routes and non-tracking query parameters."""
    if not isinstance(url, str) or len(url) > 1000 or re.search(r'[\s\\<>"\x00-\x1f\x7f]', url):
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
            return None
        if SECRET.search(parts.query) or SECRET.search(parts.fragment):
            return None
        params = parse_qsl(parts.query, keep_blank_values=True, errors="strict", max_num_fields=100)
        if any(SECRET.match(k + "=") for k, _ in params):
            return None
        query = tuple((k, v) for k, v in params if not k.lower().startswith("utm_"))
        fragment = parts.fragment if parts.fragment.startswith(("/", "!")) else ""
        port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)
        return parts.scheme, parts.hostname, port, parts.path or "/", query, fragment
    except (ValueError, UnicodeError):
        return None


def _links(text):
    if not isinstance(text, str):
        return
    for match in URL.finditer(text):
        url = match.group().rstrip(".,;:!?*\x60”’")
        # Ignore Markdown's closing delimiter without truncating URLs with balanced parentheses.
        depth = 0
        for i, char in enumerate(url):
            if char == "(":
                depth += 1
            elif char == ")":
                if not depth:
                    url = url[:i]
                    break
                depth -= 1
        key = _link_key(url.replace("&amp;", "&"))
        if key:
            yield key


def _observations(tasks, earliest, start, end):
    """Index each answer once even if several publications share a link."""
    observations = {}
    linked_answers = set()
    if not earliest:
        return observations, 0
    for task in tasks:
        if (task.get("channel") != "web" or task.get("status") != "completed"
                or task.get("reviewed") != 1 or task.get("deleted_at")):
            continue
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id or task_id in linked_answers:
            continue
        at = _timestamp(task.get("sent_at") or task.get("created_at"), timezone.utc)
        if not at or not start <= at.date() <= end:
            continue
        seen = {key for key in _links(task.get("answer")) if key in earliest and at >= earliest[key]}
        if not seen:
            continue
        # An echo of a link supplied in the question is not an independent observation.
        seen.difference_update(_links(task.get("prompt")))
        seen.difference_update(_links(task.get("keyword")))
        for key in seen:
            observations.setdefault(key, []).append((at, task_id))
        if seen:
            linked_answers.add(task_id)
    for rows in observations.values():
        rows.sort()
    return observations, len(linked_answers)


def _metrics(record):
    values = record.get("metrics")
    if not isinstance(values, dict):
        return {}
    return {k: v for k, v in values.items() if k in METRICS and type(v) is int
            and 0 <= v <= (1 if k == "indexed" else 1_000_000_000)}


def publication_report(articles, tasks, *, days=30, today=None):
    """All current plans and publications, plus observations during the chosen Beijing days.

    Counts use one record per article/platform. Dates of reviewed answers follow the
    project's sent-at (or created-at) convention. Future plans never count as posts.
    """
    if type(days) is not int or not 1 <= days <= 366:
        raise ValueError("请选择 1 至 366 天")
    end = today or datetime.now(BEIJING).date()
    start = end - timedelta(days=days - 1)
    posts, plans, earliest = [], [], {}
    for article in articles:
        publications = article.get("publications") or {}
        schedules = article.get("plans") or {}
        platforms = article.get("platforms", [*publications, *schedules])
        for pid in dict.fromkeys(platforms or []):
            pub = publications.get(pid) or {}
            planned = schedules.get(pid) or {}
            published = pub.get("state") == "published"
            stamp = _timestamp(pub.get("published_at") if published else planned.get("publish_at"), BEIJING)
            if not stamp or (published and stamp.date() > end):
                continue
            metrics = _metrics(pub) if published else {}
            url = pub.get("url", "") if published else ""
            key = _link_key(url) if url else None
            item = {
                "article_id": article["id"], "title": article.get("title", ""),
                "query": article.get("query", ""), "platform": pid, "url": url if key else "",
                "published_at": stamp.isoformat() if published else "",
                "publish_at": "" if published else stamp.isoformat(),
                "has_metrics": bool(metrics), "metrics": metrics, "link_hits": 0, "task_id": "",
            }
            if published:
                item["reason"] = "published" if metrics else "metrics"
                posts.append(item)
                if key:
                    earliest[key] = min(stamp, earliest.get(key, stamp))
            else:
                item["reason"] = "due" if stamp.date() <= end else "scheduled"
                plans.append(item)

    observations, linked_answers = _observations(tasks, earliest, start, end)
    for item in posts:
        rows = observations.get(_link_key(item["url"]))
        if rows:
            at = datetime.fromisoformat(item["published_at"])
            item["link_hits"] = len(rows) - bisect_left(rows, (at,))
            if item["link_hits"]:
                item["task_id"] = rows[-1][1]

    # ISO timestamps are all in the same timezone. Return bounded lists, count every row.
    posts.sort(key=lambda item: item["published_at"], reverse=True)
    plans.sort(key=lambda item: item["publish_at"])
    due = sum(item["reason"] == "due" for item in plans)
    unmeasured = [item for item in reversed(posts) if not item["has_metrics"]]
    window = [item for item in posts if item["published_at"][:10] >= start.isoformat()]
    return {
        "published": len(posts), "with_metrics": len(posts) - len(unmeasured),
        "missing_metrics": len(unmeasured), "window_published": len(window),
        "window_with_metrics": sum(item["has_metrics"] for item in window),
        "pending": len(plans), "due": due,
        "linked_posts": sum(item["link_hits"] > 0 for item in posts),
        "linked_answers": linked_answers,
        "followups": (plans[:due] + unmeasured + plans[due:])[:12],
        "posts": posts[:20],
    }
