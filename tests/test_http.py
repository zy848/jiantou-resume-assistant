from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

_IMPORT_TEMPORARY = tempfile.TemporaryDirectory()
_PREVIOUS_DB_PATH = os.environ.get("RESUME_ASSISTANT_DB")
os.environ["RESUME_ASSISTANT_DB"] = str(Path(_IMPORT_TEMPORARY.name) / "import.db")
import server as server_module
from resume_assistant.database import AppDatabase
from resume_assistant.llm import LLMError
from resume_assistant.storage import ProfileStore


class LocalLLM:
    available = False
    model = "local-fallback"


class ImprovementLLM:
    available = True
    model = "deepseek-test"

    def improve_profile(self, profile):
        proposed = json.loads(json.dumps(profile))
        proposed["basics"]["full_name"] = "模型不应覆盖的姓名"
        proposed["summary"] = "表达更清楚的产品与 AI 经历简介"
        proposed.pop("source_text", None)
        return {
            "profile": proposed,
            "improvements": ["优化了职业简介的表达"],
            "missing_questions": ["是否有可公开的作品集链接？"],
            "warnings": [],
        }


class AuthenticationFailingLLM:
    available = True
    model = "deepseek-test"

    def analyze_job(self, _profile, _job):
        raise LLMError("DeepSeek API Key 无效或已失效", "authentication")


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        server_module.APP.store = ProfileStore(str(Path(cls.temporary.name) / "profile.json"))
        server_module.APP.database = AppDatabase(str(Path(cls.temporary.name) / "app.db"))
        server_module.APP.llm = LocalLLM()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_module.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.temporary.cleanup()
        if _PREVIOUS_DB_PATH is None:
            os.environ.pop("RESUME_ASSISTANT_DB", None)
        else:
            os.environ["RESUME_ASSISTANT_DB"] = _PREVIOUS_DB_PATH
        _IMPORT_TEMPORARY.cleanup()

    def setUp(self):
        self.case_temporary = tempfile.TemporaryDirectory()
        server_module.APP.store = ProfileStore(str(Path(self.case_temporary.name) / "profile.json"))
        server_module.APP.database = AppDatabase(str(Path(self.case_temporary.name) / "app.db"))
        server_module.APP.llm = LocalLLM()
        server_module.APP.llm_status = "missing"
        server_module.APP.llm_error = ""

    def tearDown(self):
        self.case_temporary.cleanup()

    def request(self, path, payload=None, origin="http://127.0.0.1:8765"):
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json", "Origin": origin},
            method="POST" if payload is not None else "GET",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=2) as response:
            return response.status, json.loads(response.read()) if path.startswith("/api/") else response.read()

    def test_health_import_and_plan(self):
        status, health = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertFalse(health["profile_ready"])

        _, imported = self.request("/api/profile/import", {"text": "张明\nzhang@example.com\n技能：Python，产品设计"})
        self.assertEqual(imported["profile"]["basics"]["full_name"], "张明")

        _, plan = self.request(
            "/api/plan",
            {
                "fields": [{"field_id": "name", "label": "姓名", "type": "text"}],
                "page": {"title": "产品经理", "url": "https://example.test", "text": "产品规划"},
                "optimize": True,
            },
        )
        self.assertEqual(plan["mode"], "local-fallback")
        self.assertEqual(plan["items"][0]["value"], "张明")

    def test_static_pages_load(self):
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("简投".encode(), body)
        status, body = self.request("/demo.html")
        self.assertEqual(status, 200)
        self.assertIn("AI 产品经理".encode(), body)

    def test_html_resume_file_import(self):
        html = """<!doctype html><html><body><h1>王宁</h1><p>wang@example.com</p><h2>能力标签</h2><ul><li>Python</li><li>产品设计</li></ul></body></html>"""
        _, imported = self.request(
            "/api/profile/import-file",
            {"filename": "resume.html", "content": base64.b64encode(html.encode()).decode()},
        )
        self.assertEqual(imported["profile"]["basics"]["full_name"], "王宁")
        self.assertEqual(imported["profile"]["basics"]["email"], "wang@example.com")
        self.assertEqual(imported["profile"]["skills"], ["Python", "产品设计"])

    def test_ai_improvement_returns_review_draft_without_overwriting_verified_facts(self):
        self.request("/api/profile/import", {"text": "张明\nzhang@example.com\n产品与 AI 经历"})
        server_module.APP.llm = ImprovementLLM()
        try:
            _, draft = self.request("/api/profile/improve", {"profile": server_module.APP.store.load()})
            self.assertEqual(draft["mode"], "deepseek")
            self.assertEqual(draft["profile"]["basics"]["full_name"], "张明")
            self.assertEqual(draft["profile"]["summary"], "表达更清楚的产品与 AI 经历简介")
            self.assertEqual(draft["missing_questions"], ["是否有可公开的作品集链接？"])
            self.assertEqual(server_module.APP.store.load()["summary"], "")
        finally:
            server_module.APP.llm = LocalLLM()

    def test_pasted_html_source_is_converted_to_visible_resume_text(self):
        html = "<html><body><h1>周安</h1><script>not_a_name()</script><p>zhou@example.com</p></body></html>"
        _, imported = self.request("/api/profile/import", {"text": html})
        self.assertEqual(imported["profile"]["basics"]["full_name"], "周安")
        self.assertNotIn("not_a_name", imported["profile"]["source_text"])

    def test_job_workflow(self):
        self.request("/api/profile/import", {"text": "张明\nzhang@example.com\n技能：AI 产品规划，数据分析"})
        _, created = self.request(
            "/api/jobs/create",
            {"company": "星河科技", "title": "AI 产品经理", "description": "负责 AI 产品规划和数据分析"},
        )
        job_id = created["job"]["id"]
        _, analyzed = self.request("/api/jobs/analyze", {"job_id": job_id})
        self.assertEqual(analyzed["mode"], "local-fallback")
        self.assertEqual(analyzed["job"]["workflow_state"], "analyzed")
        self.assertEqual(len(analyzed["job"]["variants"]), 0)

        _, plan = self.request(
            "/api/plan",
            {
                "job_id": job_id,
                "fields": [{"field_id": "name", "label": "姓名", "type": "text"}],
                "page": {"title": "招聘申请", "url": "https://example.test/apply", "text": ""},
                "optimize": False,
            },
        )
        self.assertEqual(plan["linked_job_id"], job_id)
        _, ready_job = self.request(f"/api/jobs?id={job_id}")
        self.assertEqual(ready_job["job"]["application_status"], "ready")
        self.assertEqual(ready_job["job"]["workflow_state"], "ready_to_fill")

        _, application = self.request(
            "/api/applications/save", {"job_id": job_id, "status": "submitted", "notes": "官网投递"}
        )
        self.assertEqual(application["job"]["application_status"], "submitted")
        _, dashboard = self.request("/api/dashboard")
        self.assertEqual(dashboard["counts"]["submitted"], 1)

        _, deleted = self.request("/api/jobs/delete", {"job_id": job_id})
        self.assertTrue(deleted["deleted"])
        _, dashboard = self.request("/api/dashboard")
        self.assertEqual(dashboard["counts"]["total"], 0)

    def test_analyze_marks_rejected_key_invalid_and_keeps_local_result(self):
        self.request("/api/profile/import", {"text": "张明\nzhang@example.com\n技能：用户研究"})
        _, created = self.request(
            "/api/jobs/create",
            {"company": "示例科技", "title": "产品经理", "description": "需要用户研究能力"},
        )
        server_module.APP.llm = AuthenticationFailingLLM()
        server_module.APP.llm_status = "configured"

        _, analyzed = self.request("/api/jobs/analyze", {"job_id": created["job"]["id"]})
        _, health = self.request("/api/health")

        self.assertEqual(analyzed["mode"], "local-fallback")
        self.assertIn("API Key 无效", analyzed["warning"])
        self.assertNotIn("Authentication Fails", analyzed["warning"])
        self.assertEqual(health["llm_status"], "invalid")
        self.assertFalse(health["llm_enabled"])
        self.assertTrue(analyzed["analysis"]["matched_evidence"])

    @mock.patch("server.subprocess.run")
    def test_open_url_uses_system_browser_and_rejects_unsafe_schemes(self, run):
        _, result = self.request("/api/open-url", {"url": "https://example.com/jobs/123"})
        self.assertTrue(result["opened"])
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ["/usr/bin/open", "https://example.com/jobs/123"])

        with self.assertRaises(urllib.error.HTTPError) as context:
            self.request("/api/open-url", {"url": "javascript:alert(1)"})
        self.assertEqual(context.exception.code, 400)

    def test_rejects_untrusted_origin(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.request("/api/profile/import", {"text": "data"}, origin="https://malicious.example")
        self.assertEqual(context.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
