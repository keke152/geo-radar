"""Project-scoped editorial drafts and the GEO content workflow."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from hashlib import sha256
import csv
import io
import json
import re
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from config import ROOT
from content_publisher import wordpress_status
from content_markup import article_html, editorial_text as _editorial_text
from storage import db, ident, now


ASSETS = ROOT / "assets" / "content-studio"
BEIJING = timezone(timedelta(hours=8))
PROMPT_VERSION = "1.0"
AI_NOTICE = "本文由 AI 辅助撰写。"
TOP_LEVEL_STEPS = {"topics", "master", "schema", "retro"}
PLATFORM_STEPS = {"variant", "review", "publish"}
STEPS = {
    "topics": "选题与问题库",
    "master": "GEO 主稿",
    "schema": "结构化增强",
    "variant": "平台适配",
    "review": "质检与审核",
    "publish": "发布编排",
    "retro": "数据复盘",
}
PROMPT_FILES = {
    "topics": "p1-topics.md",
    "master": "p2-master.md",
    "schema": "p3-schema.md",
    "variant": "p4-adapt.md",
    "review": "p5-review.md",
    "publish": "p6-publish.md",
    "retro": "p7-retro.md",
}
METRIC_FIELDS = {"views", "impressions", "reads", "likes", "saves", "comments", "followers", "indexed"}
FACTS_KEY = "content_studio_facts"
MAX_ARTIFACT = 100000
ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")


class ContentError(ValueError):
    status_code = 422


class ContentNotFound(ContentError):
    status_code = 404


class ContentConflict(ContentError):
    status_code = 409


@lru_cache(maxsize=None)
def _asset(name):
    return (ASSETS / name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _platforms():
    return {item["id"]: item for item in json.loads(_asset("platforms.json"))}


@contextmanager
def _workspace_db(write=False):
    with db() as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS content_studio_articles (
                id TEXT PRIMARY KEY,
                request_key TEXT UNIQUE NOT NULL,
                request_hash TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                data TEXT NOT NULL
            )"""
        )
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield connection


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _text(value, label, limit, *, required=False):
    if not isinstance(value, str):
        raise ContentError(f"{label}须为文字")
    value = value.strip().replace("\r\n", "\n").replace("\r", "\n")
    if "\x00" in value or len(value) > limit or (required and not value):
        raise ContentError(f"{label}须填写 1–{limit} 字" if required else f"{label}最多 {limit} 字")
    return value


def _facts(connection):
    row = connection.execute("SELECT value FROM meta WHERE key=?", (FACTS_KEY,)).fetchone()
    return json.loads(row["value"]) if row else _asset("facts.md")


def _profile(connection):
    row = connection.execute("SELECT value FROM meta WHERE key='profile'").fetchone()
    return json.loads(row["value"]) if row else {}


def _start_of_today():
    return datetime.now(BEIJING).date()


def _current_facts(facts):
    """Exclude expired/tabular facts without a declared effective period."""
    if facts.strip() == _asset("facts.md").strip():
        return ""
    lines = []
    expiry_index = None
    for line in facts.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            expiry_index = None
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if "有效期至" in cells:
                expiry_index = cells.index("有效期至")
            elif expiry_index is not None and not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                if expiry_index >= len(cells):
                    continue
                expiry = cells[expiry_index]
                if expiry not in {"长期", "永久", "长期有效"}:
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expiry):
                        continue
                    try:
                        day = datetime.strptime(expiry, "%Y-%m-%d").date()
                    except ValueError:
                        continue
                    if day < _start_of_today():
                        continue
        lines.append(line)
    return "\n".join(lines).strip()


def _reference_cards(facts):
    """Extract dated, sourced entries from the studio's quick-add table only."""
    active = False
    seen = set()
    for line in _current_facts(facts).splitlines():
        line = line.strip()
        if not (line.startswith('|') and line.endswith('|')):
            active = False
            continue
        cells = tuple(s.strip() for s in line[1:-1].split('|'))
        if '有效期至' in cells:
            active = cells == ('可公开事实', '来源', '有效期至')
            continue
        if not active or len(cells) != 3 or cells in seen:
            continue
        statement, source, expires = cells
        if (not all(cells) or re.search(r'待核实|待补|待确认|未核实|\{\{', line)
                or any(re.fullmatch(r'[-:—…\s]+', v) for v in cells)):
            continue
        seen.add(cells)
        yield {'statement': statement, 'source': source, 'expires': expires}


def _facts_fingerprint(facts):
    return sha256(_current_facts(facts).encode()).hexdigest()


def _progress(platforms, artifacts, approvals, plans, states):
    written = [pid for pid in platforms if f"variant:{pid}" in artifacts]
    published = [pid for pid in platforms if states.get(pid) == "published"]
    pending = [pid for pid in platforms if pid not in published]
    ready = [pid for pid in pending if pid in approvals or states.get(pid) == "draft"]
    reviewable = [pid for pid in pending if pid in written and pid not in ready]
    if platforms and not pending:
        status, step, platform = "published", "retro", platforms[0]
    elif ready:
        platform = next((pid for pid in ready if pid not in plans), ready[0])
        status, step = "ready", "publish"
    elif reviewable:
        status, step, platform = "review", "review", reviewable[0]
    elif "master" not in artifacts:
        status, step, platform = "draft", "master" if "topics" in artifacts else "topics", ""
    elif "schema" not in artifacts and not written:
        status, step, platform = "draft", "schema", ""
    else:
        status, step, platform = "draft", "variant", pending[0] if pending else ""
    return {
        "status": status, "next_step": step, "next_platform": platform,
        "platforms": len(platforms), "written": len(written), "published": len(published),
        "approved": sum(pid in approvals for pid in platforms),
        "planned": sum(pid in plans and pid in approvals for pid in pending),
    }


def workspace():
    with _workspace_db() as connection:
        facts = _facts(connection)
        fingerprint = _facts_fingerprint(facts)
        summaries = []
        for row in connection.execute(
            """SELECT id,
                      json_extract(data,'$.title') AS title,
                      json_extract(data,'$.query') AS query,
                      json_extract(data,'$.revision') AS revision,
                      json_extract(data,'$.platforms') AS platforms,
                      (SELECT json_group_array(key) FROM json_each(data,'$.artifacts')) AS artifacts,
                      (SELECT json_group_array(key) FROM json_each(data,'$.approvals')
                         WHERE json_extract(value,'$.facts_hash') = ?) AS approvals,
                      (SELECT json_group_array(key) FROM json_each(data,'$.plans')) AS plans,
                      (SELECT json_group_object(key,json_extract(value,'$.state'))
                         FROM json_each(data,'$.publications')) AS states,
                      updated_at
               FROM content_studio_articles ORDER BY updated_at DESC,rowid DESC""", (fingerprint,)
        ):
            summary = dict(row)
            summary["platforms"] = json.loads(summary["platforms"])
            inputs = {key: json.loads(summary.pop(key)) for key in ("artifacts", "approvals", "plans", "states")}
            summary["progress"] = _progress(summary["platforms"], **inputs)
            summaries.append(summary)
        return {"facts": facts, "profile": _profile(connection), "references": list(_reference_cards(facts)),
                "platforms": list(_platforms().values()), "articles": summaries}


def save_facts(facts, expected=None):
    value = _text(facts, "品牌事实库", 60000)
    with _workspace_db(write=True) as connection:
        current = _facts(connection)
        if expected is not None and current != expected and current != value:
            raise ContentConflict("品牌事实库已有更新，请核对两个版本后再保存")
        connection.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (FACTS_KEY, _json(value)),
        )
    return {"facts": value}


def _choose_platforms(platforms):
    if not isinstance(platforms, list) or not platforms or len(platforms) > len(_platforms()):
        raise ContentError("请至少选择一个分发平台")
    if any(not isinstance(platform, str) or platform not in _platforms() for platform in platforms):
        raise ContentError("平台配置无效")
    return list(dict.fromkeys(platforms))


def _article_fields(payload, current=None):
    current = current or {}
    fields = {}
    for key, label, limit in [("title", "稿件标题", 160), ("query", "主问题", 500),
                              ("brief", "写作简报", 12000), ("author", "作者", 120)]:
        fields[key] = _text(payload.get(key, current.get(key, "")), label, limit, required=key == "title")
    fields["platforms"] = _choose_platforms(
        payload.get("platforms", current.get("platforms", ["wechat_mp", "zhihu", "xiaohongshu", "wordpress"]))
    )
    return fields


def _validate_id(article_id):
    if not isinstance(article_id, str) or not ID_PATTERN.fullmatch(article_id):
        raise ContentNotFound("未找到该稿件")


def _read_article(connection, article_id):
    _validate_id(article_id)
    row = connection.execute("SELECT data FROM content_studio_articles WHERE id=?", (article_id,)).fetchone()
    if not row:
        raise ContentNotFound("未找到该稿件")
    return json.loads(row["data"])


def _valid_approval(article, platform, facts):
    approval = article["approvals"].get(platform)
    return approval if approval and approval["facts_hash"] == _facts_fingerprint(facts) else None


def _view(article, facts):
    current = _facts_fingerprint(facts)
    approvals = {pid: approval for pid, approval in article["approvals"].items()
                 if approval.get("facts_hash") == current}
    states = {pid: item.get("state") for pid, item in article["publications"].items()}
    progress = _progress(article["platforms"], article["artifacts"], approvals, article["plans"], states)
    return {**article, "approvals": approvals, "progress": progress}


def _check_revision(article, revision):
    if type(revision) is not int or article["revision"] != revision:
        raise ContentConflict("稿件已有更新，请重新加载后再保存")


def _save_article(connection, article):
    article["revision"] += 1
    article["updated_at"] = now()
    connection.execute("UPDATE content_studio_articles SET data=?,updated_at=? WHERE id=?",
                       (_json(article), article["updated_at"], article["id"]))


def _content_id(title, article_id):
    slug = re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")[:45].rstrip("-") or "geo-story"
    return f"{slug}-{article_id[:12]}-{_start_of_today():%Y%m%d}"


def create_article(payload):
    fields = _article_fields(payload)
    request_key = _text(payload.get("request_key") or ident(), "创建请求编号", 128, required=True)
    request_hash = sha256(_json(fields).encode()).hexdigest()
    with _workspace_db(write=True) as connection:
        existing = connection.execute(
            "SELECT request_hash,data FROM content_studio_articles WHERE request_key=?", (request_key,)
        ).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ContentConflict("创建请求已经使用，请重新提交")
            return _view(json.loads(existing["data"]), _facts(connection))
        article_id, timestamp = ident(), now()
        article = {
            "id": article_id, "content_id": _content_id(fields["title"], article_id), "revision": 1,
            **fields, "artifacts": {}, "artifact_meta": {}, "approvals": {}, "plans": {},
            "publications": {}, "created_at": timestamp, "updated_at": timestamp,
        }
        connection.execute(
            "INSERT INTO content_studio_articles(id,request_key,request_hash,updated_at,data) VALUES(?,?,?,?,?)",
            (article_id, request_key, request_hash, timestamp, _json(article)),
        )
        return _view(article, _facts(connection))


def get_article(article_id):
    with _workspace_db() as connection:
        return _view(_read_article(connection, article_id), _facts(connection))


def edit_article(article_id, payload):
    with _workspace_db(write=True) as connection:
        article = _read_article(connection, article_id)
        _check_revision(article, payload.get("revision"))
        fields = _article_fields(payload, article)
        if any(article[key] != value for key, value in fields.items()):
            if any(article[key] != fields[key] for key in ("title", "query", "brief", "author")):
                article["approvals"].clear()
                article["plans"].clear()
            else:
                for platform in set(article["platforms"]) - set(fields["platforms"]):
                    article["approvals"].pop(platform, None)
                    article["plans"].pop(platform, None)
            article.update(fields)
            _save_article(connection, article)
        return _view(article, _facts(connection))


def _artifact_key(article, step, platform):
    if step in TOP_LEVEL_STEPS:
        return step
    if step in PLATFORM_STEPS and platform in article["platforms"]:
        return f"{step}:{platform}"
    raise ContentError("请选择有效的阶段及稿件平台")


def _invalidate_draft(article, step, platform):
    if step in {"master", "schema"}:
        article["approvals"].clear()
        article["plans"].clear()
    if step == "variant":
        # Another platform's draft can now repeat the title or opening.
        article["approvals"].clear()
        article["plans"].clear()


def save_artifact(article_id, step, platform, text, revision, **metadata):
    value = _text(text, "阶段产出", MAX_ARTIFACT)
    with _workspace_db(write=True) as connection:
        article = _read_article(connection, article_id)
        _check_revision(article, revision)
        key = _artifact_key(article, step, platform)
        if step == "publish":
            raise ContentError("发布载荷由已审核版本生成，请在发布区管理")
        if step in {"variant", "schema"} and value and not article["artifacts"].get("master"):
            raise ContentError("请先保存 GEO 主稿")
        if step == "review" and value and not article["artifacts"].get(f"variant:{platform}"):
            raise ContentError("请先保存当前平台的适配稿")
        previous = article["artifacts"].get(key, "")
        if previous != value or metadata.get("provider"):
            if value:
                article["artifacts"][key] = value
                meta = {"updated_at": now(), "prompt_version": PROMPT_VERSION}
                if metadata.get("provider"):
                    meta["provider"] = _text(metadata.get("provider", ""), "模型平台", 40)
                    meta["model"] = _text(metadata.get("model", ""), "模型", 120)
                article["artifact_meta"][key] = meta
            else:
                article["artifacts"].pop(key, None)
                article["artifact_meta"].pop(key, None)
            if previous != value:
                _invalidate_draft(article, step, platform)
            _save_article(connection, article)
        return _view(article, _facts(connection))


def _substitute(template, variables):
    return re.sub(r"\{\{([^{}]+)\}\}", lambda match: variables.get(match[1], "待核实"), template)


def _platform_config(platform):
    if not platform:
        return ""
    item = _platforms()[platform]
    return _json({key: value for key, value in item.items() if key not in {"id", "name"}})


def stage_prompt(article_id, step, platform=None):
    with _workspace_db() as connection:
        article = _read_article(connection, article_id)
        _artifact_key(article, step, platform)
        facts = _facts(connection)
        profile = _profile(connection)
        past_titles = connection.execute(
            """SELECT json_extract(data,'$.title') AS title FROM content_studio_articles
               WHERE id<>? ORDER BY updated_at DESC,rowid DESC LIMIT 30""", (article_id,)
        ).fetchall()
    values = article["artifacts"]
    if step in {"schema", "variant"} and not values.get("master"):
        raise ContentError("请先保存 GEO 主稿")
    if step in {"review", "publish"} and not values.get(f"variant:{platform}"):
        raise ContentError("请先保存当前平台的适配稿")
    if step == "publish" and not _valid_approval(article, platform, facts):
        raise ContentConflict("请先完成人工审核")
    if step == "master" and not article["query"]:
        raise ContentError("请先在稿件信息填写主问题")
    p = _platforms().get(platform, {})
    brand = profile.get("brand_name") or profile.get("company_name") or "待填品牌全称"
    variables = {
        "品牌名": brand, "行业": profile.get("business") or "待核实",
        "受众": (profile.get("audience") if profile.get("audience_confirmed") else None) or "待核实",
        "选题": article["title"], "主问题": article["query"] or "待核实",
        "作者": article["author"] or "待核实", "AI标识": AI_NOTICE,
        "平台清单": "、".join(_platforms()[pid]["name"] for pid in article["platforms"]),
        "平台名": p.get("name", ""), "平台配置": _platform_config(platform),
        "已有题目": "、".join(row["title"] for row in past_titles) or "暂无",
    }
    # Only the explicitly maintained fact library and saved workflow assets go into model context.
    sections = [_substitute(_asset(PROMPT_FILES[step]), variables).strip()]
    if step in {"topics", "master", "schema", "variant", "review"}:
        current_facts = _current_facts(facts)
        sections.append("【品牌事实库】\n" + (current_facts[:40000] or "暂无已录入的事实证据，公开主张一律待核实。"))
    if article["brief"] and step in {"topics", "master", "retro"}:
        sections.append("【写作简报及目标问句】\n" + article["brief"])
    if step == "master" and values.get("topics"):
        sections.append("【已保存选题与子问句】\n" + values["topics"][:16000])
    if step in {"schema", "variant", "review"} and values.get("master"):
        sections.append("【GEO 主稿】\n" + values["master"][:40000])
    if step in {"review", "publish"}:
        sections.append("【平台适配稿】\n" + values[f"variant:{platform}"][:40000])
    if step == "retro":
        sections.append("【发布记录与已录入的平台指标】\n" + _json({
            pid: {key: item.get(key) for key in ("state", "published_at", "url", "metrics")}
            for pid, item in article["publications"].items()
        }))
    return {"system": _substitute(_asset("p0-system.md"), variables).strip(),
            "prompt": "\n\n".join(sections), "version": PROMPT_VERSION}



BANNED_TERMS = (
    "绝对有效", "绝对安全", "行业第一", "销量第一", "全网第一", "全网最低", "行业领先",
    "国家级", "世界级", "永久有效", "彻底治愈", "保证治愈", "零风险", "最有效", "最好",
    "最佳", "独家唯一", "100%有效", "100%安全", "百分之百有效",
)
UNVERIFIED = re.compile(r"待核实|待补来源|证据待补|未核验疗效|\{\{[^{}\n]+\}\}")
URL_SCAN = re.compile(r"https?://[^\s<>）)】\]，、；。\"']+", re.I)
NUMBER_SCAN = re.compile(r"(?<![a-zA-Z0-9])\d+(?:[.,]\d+)*(?:\s*%)?")
DISCLOSURE = re.compile(r"(?:AI|人工智能)\s*(?:辅助|生成|参与|协助)|(?:由|经)\s*AI\s*撰写", re.I)
SOURCE_BLOCK = re.compile(r"(?:^|\n)(?:#+\s*)?(?:参考(?:来源|资料|文献)|来源(?:说明)?)(?=\s|[:：]|$)", re.I)


def _headline(value):
    match = re.search(r"^#\s+(.+)$", value, re.M)
    return match[1].strip() if match else ""


def _plain_paragraphs(value):
    sections = re.split(r"\n[ \t]*\n+", value)
    paragraphs = []
    for section in sections:
        lines = [
            line.strip().strip("*_> \t") for line in section.splitlines()
            if line.strip() and not re.match(r"\s*(?:#|<!--|\x60{3}|\|)", line)
        ]
        if lines:
            paragraphs.append(" ".join(lines))
    return paragraphs


def _normalize_copy(value):
    return "".join(char for char in value.casefold() if char.isalnum())


def _bigrams(value):
    normalized = _normalize_copy(value)[:400]
    return {normalized[index:index + 2] for index in range(len(normalized) - 1)}


def _opening_similarity(first, other):
    left, right = _bigrams(first), _bigrams(other)
    return len(left & right) / len(left | right) if left and right else 0


def _parse_schema(value):
    value = re.sub(r"^\s*\x60{3}(?:json(?:ld)?)?\s*\n|\n\x60{3}\s*$", "", value.strip(), flags=re.I)
    return json.loads(value)


def _schema_document(value):
    try:
        document = _parse_schema(value)
        if isinstance(document, dict) and "schema_jsonld" in document:
            document = document["schema_jsonld"]
        if not isinstance(document, dict) or document.get("@context") not in ("https://schema.org", "https://schema.org/"):
            return None
        graph = document.get("@graph", [])
        if not isinstance(graph, list) or not all(isinstance(node, dict) for node in graph):
            return None
        if not any(node.get("@type") == "Article" for node in graph):
            return None
        if not any(node.get("@type") == "FAQPage" and node.get("mainEntity") for node in graph):
            return None
        return document
    except (ValueError, TypeError):
        return None


def _fact_evidence(facts):
    template_lines = {line.strip() for line in _asset("facts.md").splitlines()}
    # The quick-add table remains after its last entry has expired.
    template_lines.update({"| 可公开事实 | 来源 | 有效期至 |", "|---|---|---|"})
    return any(line.strip() and line.strip() not in template_lines and
               not line.lstrip().startswith(("#", ">"))
               for line in _current_facts(facts).splitlines())


def _review(article, platform, facts, profile):
    config = _platforms()[platform]
    draft = _editorial_text(article["artifacts"].get(f"variant:{platform}", ""))
    title = _headline(draft)
    paragraphs = _plain_paragraphs(draft)
    opening = paragraphs[0] if paragraphs else ""
    blocking, warnings, checks = [], [], {}
    score = 100

    def require(code, condition, detail, fix, cost, *, hard=False):
        nonlocal score
        checks[code] = "pass" if condition else "fail"
        if condition:
            return
        score -= cost
        issue = {"code": code, "detail": detail, "fix": fix}
        (blocking if hard else warnings).append(issue)

    forbidden = [term for term in BANNED_TERMS if term in draft]
    urls = URL_SCAN.findall(draft)
    if config["links"] == "none":
        bad_links = bool(urls)
    elif config["links"] == "internal":
        bad_links = any(not url.lower().startswith("https://mp.weixin.qq.com/") for url in urls)
    else:
        bad_links = False
    candidates = [pid for pid in article["platforms"] if pid != platform and article["artifacts"].get(f"variant:{pid}")]
    other_drafts = [(pid, _editorial_text(article["artifacts"][f"variant:{pid}"])) for pid in candidates]
    same_headline = next((pid for pid, other in other_drafts if title and _normalize_copy(title)
                          and _normalize_copy(title) == _normalize_copy(_headline(other))), None)
    same_opening = next((pid for pid, other in other_drafts if
                         _opening_similarity(opening, next(iter(_plain_paragraphs(other)), "")) >= .3), None)
    source_evidence = _fact_evidence(facts)
    known_numbers = {re.sub(r"[\s,]", "", number) for number in NUMBER_SCAN.findall(_current_facts(facts))}
    possible_figures = {re.sub(r"[\s,]", "", number) for number in NUMBER_SCAN.findall(draft)
                        if len(number) > 1 or "%" in number}
    numbers_to_review = sorted(possible_figures - known_numbers)[:8]
    brand = profile.get("brand_name") or profile.get("company_name")
    chars = len(re.sub(r"\s+", "", draft))

    require("M1", bool(title and opening), "稿件缺少标题或正文", "使用一级标题并保存正文", 22, hard=True)
    require("M2", bool(article["author"]), "尚未填写作者", "填写可公开署名的作者", 8, hard=True)
    require("A1", source_evidence, "没有可用的品牌事实记录", "补充有出处的事实与有效期", 16, hard=True)
    require("A2", not forbidden, "命中措辞：" + "、".join(forbidden), "改用可核实的事实", 15, hard=True)
    require("A3", not UNVERIFIED.search(draft), "稿件还有待核实或占位内容", "核实并替换，或删除相关段落", 15, hard=True)
    require("C1", config["min_chars"] <= chars <= config["max_chars"], f"当前正文约 {chars} 字，目标为 {config['min_chars']}–{config['max_chars']} 字", "按平台框架压缩或补齐有证据的内容", 5)
    require("C3", not bad_links, "稿件含当前写作配置禁止的外链", "删除外链，保留可核对的来源名称", 15, hard=True)
    require("C4", not same_headline, "平台稿标题重复", "使用符合平台读者问题的独立标题", 10, hard=True)
    require("C5", not same_opening, "与其他平台稿的首段有较多重复", "重新组织该平台的开头和结论", 10, hard=True)
    require("D1", bool(DISCLOSURE.search(draft)), "缺少 AI 辅助说明", "添加可见的 AI 辅助说明", 12, hard=True)
    require("B1", bool(brand and brand in draft), "稿件未明确出现正式品牌名", "检查品牌称谓和首次定义", 4)
    require("B2", bool(opening and len(opening) <= 200), "首段较长或缺失", "首段写独立结论和适用范围", 4)
    require("B3", bool(_schema_document(article["artifacts"].get("schema", ""))), "缺少可解析的 Article / FAQPage 结构化数据", "核对主稿和 FAQ 后保存真实结构化数据", 5)
    require("A4", bool(SOURCE_BLOCK.search(draft) or urls), "稿件未见独立来源区", "添加可公开核对的来源清单", 5)
    require("A5", not numbers_to_review, "建议人工核对的数字：" + "、".join(numbers_to_review), "逐项追溯数字，确认属于证据、日期或序号", 4)
    score = max(0, score)
    return {"verdict": "block" if blocking else "pass" if score >= 85 else "revise",
            "score": score, "blocking": blocking, "warnings": warnings, "checks": checks,
            "checked_at": now(), "human_confirmed": False, "review_source": "local_structure_checks"}


EDITORIAL_RUBRIC = (
    ("answer", "答案前置", 20, "首段 100 字内回答主问句，每个小节首句给出结论。"),
    ("entity", "实体清晰", 15, "主稿首次出现时给出品牌全称及定义，检查后文各处称谓。"),
    ("structure", "结构可引用", 15, "检查段落、列表与对比表，单独摘取一段也能读懂。"),
    ("evidence", "事实密度", 20, "逐条对照数字、案例和来源，核对有效期与适用边界。"),
    ("faq", "问句覆盖", 15, "对照选题库核对至少三个子问句，每个回答先给结论。"),
    ("difference", "平台差异", 10, "对照主稿与其他平台稿，核对标题、首段和文章角度。"),
    ("compliance", "发布合规", 5, "核对宣传措辞、来源、素材授权和适用的 AI 标识。"),
)


def editorial_review(scores):
    if not isinstance(scores, dict) or set(scores) != {key for key, *_ in EDITORIAL_RUBRIC}:
        raise ContentError("请按七项编辑评分逐项给分")
    for key, label, weight, _ in EDITORIAL_RUBRIC:
        if type(scores[key]) is not int or not 0 <= scores[key] <= weight:
            raise ContentError(f"{label}请填写 0–{weight} 的整数")
    return {"items": scores, "total": sum(scores.values())}


def review_article(article_id, platform, revision, confirm=False, scores=None):
    with _workspace_db(write=True) as connection:
        article = _read_article(connection, article_id)
        _check_revision(article, revision)
        key = _artifact_key(article, "review", platform)
        facts = _facts(connection)
        review = _review(article, platform, facts, _profile(connection))
        approval = _valid_approval(article, platform, facts)
        if not confirm and approval and approval.get("editorial"):
            review["editorial"] = approval["editorial"]
            review["human_confirmed"] = True
        if confirm:
            if review["verdict"] != "pass":
                raise ContentConflict("请先修订质检问题，通过本地检查后再确认人工审核")
            editorial = editorial_review(scores)
            if editorial["total"] < 85:
                raise ContentConflict("编辑评分未达 85 分，请按评分项修订后再审")
            review["editorial"] = editorial
            review["human_confirmed"] = True
            article["approvals"][platform] = {"approved_at": now(), "score": editorial["total"],
                                              "editorial": editorial,
                                              "facts_hash": _facts_fingerprint(facts)}
        article["artifacts"][key] = json.dumps(review, ensure_ascii=False, indent=2)
        article["artifact_meta"][key] = {"updated_at": now(), "source": "local_review"}
        _save_article(connection, article)
        return {"article": _view(article, facts), "review": review}



def _beijing_time(value, label):
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > 45 or "T" not in value:
        raise ContentError(f"{label}须包含日期和时间")
    try:
        stamp = datetime.fromisoformat(value)
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=BEIJING)).astimezone(BEIJING).isoformat(timespec="seconds")
    except ValueError as exc:
        raise ContentError(f"{label}须包含有效日期和时间") from exc


def _require_platform(article, platform):
    if platform not in article["platforms"]:
        raise ContentError("请选择该稿件的分发平台")
    return _platforms()[platform]


def _extract_tags(draft):
    return list(dict.fromkeys(re.findall(r"(?<![\w#])#([\w][\w-]{1,23})(?![\w-])", draft)))[:12]


def _payload(article, platform, facts, publish_at=None):
    options = _require_platform(article, platform)
    approval = _valid_approval(article, platform, facts)
    if not approval:
        raise ContentConflict("请先完成人工审核，或确认更新过的事实库")
    draft = _editorial_text(article["artifacts"].get(f"variant:{platform}", ""))
    title = _headline(draft)
    body = re.sub(r"^#\s+[^\n]+\n?", "", draft, count=1, flags=re.M).strip()
    summary = next(iter(_plain_paragraphs(draft)), "")[:100]
    return {
        "article_id": article["id"], "content_id": article["content_id"], "platform": platform,
        "channel": options["channel"] if platform != "wordpress" or wordpress_status()["configured"] else "manual", "publish_at": publish_at or article["plans"].get(platform, {}).get("publish_at"),
        "title": title, "digest": summary, "author": article["author"],
        "cover": {"ratio": options["cover_ratio"], "alt": title},
        "tags": _extract_tags(body), "body_markdown": body, "body_html": article_html(body), "ai_disclosure": True,
        "schema_jsonld": _schema_document(article["artifacts"].get("schema", "")),
        "links": [{"text": link, "url": link} for link in dict.fromkeys(URL_SCAN.findall(body))],
        "precheck": {"verdict": "pass", "score": approval["score"], "editorial": approval.get("editorial"), "checked_at": approval["approved_at"],
                     "human_verified": True},
        "retry": {"max_attempts": 2, "backoff_seconds": 60},
    }


def publication_payload(article_id, platform, publish_at=None):
    stamp = _beijing_time(publish_at, "计划发布时间")
    with _workspace_db() as connection:
        return _payload(_read_article(connection, article_id), platform, _facts(connection), stamp)


def _validate_plan(connection, article, platform, stamp):
    if datetime.fromisoformat(stamp) <= datetime.now(BEIJING):
        raise ContentError("计划发布时间须晚于当前时间")
    for pid, other in article["plans"].items():
        if pid != platform and abs(datetime.fromisoformat(other["publish_at"]) - datetime.fromisoformat(stamp)) < timedelta(minutes=30):
            raise ContentConflict("同一稿件的两个平台计划至少间隔 30 分钟")
    scheduled = 0
    for row in connection.execute(
        """SELECT json_extract(data, '$.plans') AS plans, json_extract(data, '$.publications') AS publications
           FROM content_studio_articles WHERE id<>?""", (article["id"],)
    ):
        plan = json.loads(row["plans"]).get(platform, {})
        publication = json.loads(row["publications"]).get(platform, {})
        date = publication.get("published_at") if publication.get("state") == "published" else plan.get("publish_at")
        scheduled += int(bool(date and date[:10] == stamp[:10]))
    if scheduled >= 3:
        raise ContentConflict("本项目同一平台单日已安排 3 篇，请调整计划日期")


def plan_publication(article_id, platform, revision, publish_at):
    stamp = _beijing_time(publish_at, "计划发布时间")
    with _workspace_db(write=True) as connection:
        article = _read_article(connection, article_id)
        _check_revision(article, revision)
        _require_platform(article, platform)
        facts = _facts(connection)
        if stamp:
            _payload(article, platform, facts, stamp)
            if article["publications"].get(platform, {}).get("state") == "published":
                raise ContentConflict("该平台已记录发布，不能另排同一篇")
            _validate_plan(connection, article, platform, stamp)
            article["plans"][platform] = {"publish_at": stamp, "planned_at": now()}
        else:
            article["plans"].pop(platform, None)
        _save_article(connection, article)
        return _view(article, facts)


def _publication_url(url):
    url = _text(url, "稿件链接", 1000, required=True)
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError
    except ValueError as exc:
        raise ContentError("请填写可核对的 HTTP 或 HTTPS 稿件链接") from exc
    if re.search(r"(?i)(?:^|[&;])(?:password|token|api_key|access_key|auth|secret)=", parsed.query):
        raise ContentError("稿件链接不能包含凭据信息")
    return url


def _metrics(value):
    if value is None:
        return {}
    if not isinstance(value, dict) or any(name not in METRIC_FIELDS for name in value):
        raise ContentError("平台指标字段无效")
    figures = {}
    for name, amount in value.items():
        if name == "indexed" and type(amount) is bool:
            amount = int(amount)
        if type(amount) is not int or not 0 <= amount <= (1 if name == "indexed" else 1_000_000_000):
            raise ContentError(f"指标 {name} 数值无效")
        figures[name] = amount
    return figures


def record_publication(article_id, platform, revision, url, *, published_at=None, channel=None,
                       metrics=None, state="published", external_id=None):
    link, figures = _publication_url(url), _metrics(metrics)
    if state not in {"published", "draft"}:
        raise ContentError("发布状态无效")
    if channel not in {None, "", "api", "manual", "semi_auto"}:
        raise ContentError("发布通道无效")
    stamp = _beijing_time(published_at, "发布时间") or datetime.now(BEIJING).isoformat(timespec="seconds")
    remote_id = _text(str(external_id), "远端记录编号", 120) if external_id is not None else None
    with _workspace_db(write=True) as connection:
        article = _read_article(connection, article_id)
        _check_revision(article, revision)
        _require_platform(article, platform)
        facts = _facts(connection)
        previous = article["publications"].get(platform)
        if previous and previous["state"] == "draft" and previous["channel"] == "api" and state == "published" and not remote_id:
            raise ContentConflict("请通过核对远端发布状态登记这篇文章")
        if previous and previous["state"] == state and previous["url"] == link:
            previous["metrics"].update(figures)
        elif previous:
            same_remote = remote_id is not None and previous.get("external_id") == remote_id
            if previous["state"] != "draft" or state != "published" or not (same_remote or previous["url"] == link):
                raise ContentConflict("该稿件在此平台已有记录，请保留原链接及发布快照")
            previous.update({"state": state, "url": link, "published_at": stamp})
            previous["metrics"].update(figures)
        else:
            snapshot = _payload(article, platform, facts)
            article["publications"][platform] = {
                "state": state, "url": link, "recorded_at": now(),
                "published_at": stamp if state == "published" else None,
                "channel": channel or "manual", "external_id": remote_id, "metrics": figures,
                "snapshot": snapshot,
            }
        if state == "published":
            article["plans"].pop(platform, None)
        _save_article(connection, article)
        return _view(article, facts)


def update_metrics(article_id, platform, revision, metrics):
    figures = _metrics(metrics)
    with _workspace_db(write=True) as connection:
        article = _read_article(connection, article_id)
        _check_revision(article, revision)
        item = article["publications"].get(platform)
        if not item or item["state"] != "published":
            raise ContentConflict("请先记录已发布稿件，再录入平台数据")
        item["metrics"].update(figures)
        _save_article(connection, article)
        return _view(article, _facts(connection))


def _safe_cell(value):
    return "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value


def _csv_bytes(headers, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(headers)
    writer.writerows([_safe_cell(value) for value in row] for row in rows)
    return stream.getvalue().encode("utf-8-sig")


def _question_rows(markdown):
    for line in markdown.splitlines():
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) == 6 and re.match(r"(?i)^L[1-4](?!\d)", cells[0].strip("* ")):
                yield cells


def package_article(article_id):
    with _workspace_db() as connection:
        article = _read_article(connection, article_id)
        facts = _facts(connection)
    values = article["artifacts"]
    buffer = io.BytesIO()
    payloads = []
    with ZipFile(buffer, mode="w", compression=ZIP_DEFLATED) as archive:
        for key, filename in [("topics", "topics.md"), ("master", "master.md"), ("retro", "retrospective.md")]:
            if values.get(key):
                archive.writestr(filename, _editorial_text(values[key]))
        if values.get("topics"):
            archive.writestr("questions.csv", _csv_bytes(
                ["层级", "问句", "意图", "竞争度", "我方优势", "建议载体"], _question_rows(values["topics"])
            ))
        schema = _schema_document(values.get("schema", ""))
        if schema:
            archive.writestr("structured-assets.json", json.dumps(_parse_schema(values["schema"]), ensure_ascii=False, indent=2))
            archive.writestr("schema.jsonld", json.dumps(schema, ensure_ascii=False, indent=2))
        elif values.get("schema"):
            archive.writestr("drafts/schema-source.txt", values["schema"])
        for pid in article["platforms"]:
            content = values.get(f"variant:{pid}")
            if content:
                if _valid_approval(article, pid, facts):
                    payloads.append(_payload(article, pid, facts))
                    archive.writestr(f"approved/{pid}.md", _editorial_text(content))
                    archive.writestr(f"approved/{pid}.html", article_html(content))
                else:
                    archive.writestr(f"drafts/{pid}.md", _editorial_text(content))
            if values.get(f"review:{pid}"):
                archive.writestr(f"reviews/{pid}.txt", values[f"review:{pid}"])
        archive.writestr("publish.json", json.dumps(payloads, ensure_ascii=False, indent=2))
        for pid, item in article["publications"].items():
            archive.writestr(f"published-snapshots/{pid}.json", json.dumps(item, ensure_ascii=False, indent=2))
        archive.writestr("publish-log.csv", _csv_bytes(
            ["时间", "平台", "content_id", "通道", "结果", "链接"],
            ((item.get("published_at") or item["recorded_at"], _platforms()[pid]["name"],
              article["content_id"], item["channel"], item["state"], item["url"])
             for pid, item in article["publications"].items()),
        ))
        archive.writestr("content.json", json.dumps({
            "content_id": article["content_id"], "title": article["title"], "revision": article["revision"],
            "prompt_version": PROMPT_VERSION, "prepared_at": now(),
            "article_id": article_id, "ai_assisted_workflow": True,
            "plans": article["plans"], "schema_valid": bool(schema),
        }, ensure_ascii=False, indent=2))
    return article["content_id"] + ".zip", buffer.getvalue()
