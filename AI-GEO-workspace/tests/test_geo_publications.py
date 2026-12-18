"""Publication follow-up uses verified answers and public article links only."""

from datetime import date
import unittest

from geo_publications import publication_report


TODAY = date(2026, 12, 16)
URL = "https://example.org/guide"
STAMP = "2026-12-16T09:30:00+08:00"


def article(**posts):
    return {"id": "a", "publications": posts}


def post(url=URL, stamp=STAMP, **fields):
    return {"state": "published", "published_at": stamp, "url": url, **fields}


def answer(tid, text=URL, **fields):
    return {"id": tid, "channel": "web", "status": "completed", "reviewed": 1,
            "created_at": STAMP, "answer": text, **fields}


def report(item, tasks=(), days=1):
    return publication_report([item], tasks, days=days, today=TODAY)


class PublicationTests(unittest.TestCase):
    def test_only_reviewed_completed_web_answers_at_or_after_publication(self):
        invalid = [{"channel": "api"}, {"reviewed": 0}, {"status": "running"},
                   {"deleted_at": STAMP}, {"sent_at": "2026-12-16T01:29:59Z"},
                   {"sent_at": "bad"}, {"sent_at": "2026-12-16T16:00:00Z"}]
        tasks = [answer(str(i), **extra) for i, extra in enumerate(invalid)]
        tasks += [answer("equal", sent_at="2026-12-16T01:30:00Z"),
                  answer("last", sent_at="2026-12-16T15:59:59Z")]
        result = report(article(site=post()), tasks)
        self.assertEqual(result["linked_answers"], 2)
        self.assertEqual(result["posts"][0]["task_id"], "last")

    def test_independent_answer_count_across_shared_and_repeated_links(self):
        later = "2026-12-16T10:30:00+08:00"
        item = article(site=post(), mirror=post(stamp=later), blog=post(URL + "/2"))
        first = answer("first", f"{URL} {URL} {URL}/2")
        result = report(item, [first, first, answer("later", sent_at=later)])
        self.assertEqual(result["linked_answers"], 2)
        self.assertEqual(result["linked_posts"], 3)
        self.assertEqual({p["platform"]: p["link_hits"] for p in result["posts"]},
                         {"site": 2, "mirror": 1, "blog": 1})

    def test_url_identity_and_tracking_parameters(self):
        item = article(site=post(URL + "?id=7"))
        tasks = [answer("valid", "见 https://EXAMPLE.org:443/guide?id=7&amp;utm_medium=cpc#section。"),
                 answer("wrong", URL + "?id=77"), answer("other", URL + "?id=7#/next"),
                 answer("path", URL + "/?id=7"), answer("port", "https://example.org:9000/guide?id=7"),
                 answer("scheme", "http://example.org/guide?id=7")]
        result = report(item, tasks)
        self.assertEqual(result["linked_answers"], 1)
        self.assertEqual(result["posts"][0]["task_id"], "valid")

    def test_markdown_inline_text_and_prompt_echo(self):
        link = URL + "(v2)"
        markup = f"见[原文]({link})中的描述。"
        item = article(site=post(link))
        result = report(item, [answer("valid", markup), answer("echo", link, prompt=markup),
                               answer("also-echo", link, keyword=link + "?utm_source=test")])
        self.assertEqual(result["linked_answers"], 1)
        self.assertEqual(result["posts"][0]["task_id"], "valid")

    def test_credential_links_are_neither_exposed_nor_counted(self):
        for link in ("https://demo:x@example.org/guide", URL + "?%74oken=x",
                     URL + "#/docs?token=x", URL + "#?access_token=x"):
            with self.subTest(link=link):
                result = report(article(site=post(link)), [answer("t", link)])
                self.assertFalse(result["posts"][0].get("url"))
                self.assertEqual(result["linked_answers"], 0)

    def test_window_counts_and_metrics_independent_of_old_publications(self):
        item = article(old=post(stamp="2026-12-15T15:59:59Z", metrics={"reads": 100}),
                       start=post(URL + "/2", "2026-12-15T16:00:00Z", metrics={"views": 0, "indexed": 0}),
                       bad=post(URL + "/3", metrics={"likes": -1, "indexed": 2, "reads": True}),
                       future=post(stamp="2026-12-16T16:00:00Z"))
        result = report(item, [answer("ref-old"), answer("before", sent_at="2026-12-15T15:59:59Z")])
        self.assertEqual((result["published"], result["window_published"]), (3, 2))
        self.assertEqual((result["with_metrics"], result["window_with_metrics"]), (2, 1))
        self.assertEqual(result["linked_answers"], 1)
        self.assertEqual([p["platform"] for p in result["followups"]], ["bad"])

    def test_unpublished_plans_are_reminders_and_today_is_due(self):
        item = article(actual=post(), draft=post(state="draft"))
        item["plans"] = {"actual": {"publish_at": STAMP}, "draft": {"publish_at": STAMP},
                         "next": {"publish_at": "2026-12-16T16:00:00Z"}}
        result = report(item)
        self.assertEqual((result["published"], result["due"], result["pending"]), (1, 1, 2))
        self.assertEqual([p["reason"] for p in result["followups"]], ["due", "metrics", "scheduled"])

    def test_display_limits_do_not_reduce_totals(self):
        items = [{"id": str(i), "publications": {"site": post()}} for i in range(25)]
        result = publication_report(items, [answer("one")], today=TODAY)
        self.assertEqual((len(result["posts"]), len(result["followups"])), (20, 12))
        self.assertEqual((result["window_published"], result["missing_metrics"]), (25, 25))
        self.assertEqual((result["linked_posts"], result["linked_answers"]), (25, 1))
