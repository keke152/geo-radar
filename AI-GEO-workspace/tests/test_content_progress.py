"""Current editorial progress should agree between library and detail views."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_workspace  # Isolate application imports from the desktop runtime.
import content_studio as studio
import projects
import storage
from config import DEFAULT_PROFILE


class ContentProgressTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(TemporaryDirectory(prefix="geo-progress-"))
        self.enterContext(patch.object(projects, "HOME", Path(home)))
        storage.init(DEFAULT_PROFILE, seed=False)
        self.article = studio.create_article({"title": "交接记录", "query": "门店如何交接",
                                              "platforms": ["wordpress", "zhihu"]})

    def assert_stage(self, article, status, step, platform="", **counts):
        progress = article["progress"]
        self.assertEqual((progress["status"], progress["next_step"], progress["next_platform"]),
                         (status, step, platform))
        self.assertEqual(progress["platforms"], 2)
        for key, expected in counts.items():
            self.assertEqual(progress[key], expected, key)
        summary = studio.workspace()["articles"][0]
        self.assertNotIn("artifacts", summary)
        self.assertEqual(summary["progress"], progress)
        self.assertEqual(studio.get_article(article["id"])["progress"], progress)

    def test_steps_follow_the_saved_content_without_making_topics_mandatory(self):
        a = self.article
        self.assert_stage(a, "draft", "topics", written=0, published=0)
        a = studio.save_artifact(a["id"], "topics", "", "读者问句", a["revision"])
        self.assert_stage(a, "draft", "master")
        a = studio.save_artifact(a["id"], "master", "", "# 夜班交接", a["revision"])
        self.assert_stage(a, "draft", "schema")
        a = studio.save_artifact(a["id"], "schema", "", "已保存的结构化草稿", a["revision"])
        self.assert_stage(a, "draft", "variant", "wordpress")
        a = studio.save_artifact(a["id"], "variant", "zhihu", "# 如何交接？", a["revision"])
        self.assert_stage(a, "review", "review", "zhihu", written=1, approved=0)

    def test_legacy_plans_approvals_and_remote_drafts_are_distinct_from_publication(self):
        # Exercise records stored before the library offered progress, including a removed target.
        article_id = self.article["id"]
        with studio._workspace_db(write=True) as db:
            stored = studio._read_article(db, article_id)
            current = studio._facts_fingerprint(studio._facts(db))
            stored["artifacts"] = {"master": "主稿", "variant:zhihu": "回答稿", "variant:wordpress": "站点稿"}
            stored["approvals"]["zhihu"] = {"facts_hash": current}
            stored["plans"]["zhihu"] = {"publish_at": "2030-01-01T09:00:00+08:00"}
            stored["publications"] = {"wordpress": {"state": "draft"}, "wechat_mp": {"state": "published"}}
            studio._save_article(db, stored)
        self.assert_stage(studio.get_article(article_id), "ready", "publish", "wordpress",
                          approved=1, planned=1, published=0)
        studio.save_facts("新品牌材料，长期有效")
        self.assert_stage(studio.get_article(article_id), "ready", "publish", "wordpress",
                          approved=0, planned=0, published=0)
        with studio._workspace_db(write=True) as db:
            stored = studio._read_article(db, article_id)
            stored["publications"]["wordpress"]["state"] = "published"
            studio._save_article(db, stored)
        self.assert_stage(studio.get_article(article_id), "review", "review", "zhihu", published=1)
        with studio._workspace_db(write=True) as db:
            stored = studio._read_article(db, article_id)
            stored["publications"]["zhihu"] = {"state": "published"}
            studio._save_article(db, stored)
        self.assert_stage(studio.get_article(article_id), "published", "retro", "wordpress", published=2)
