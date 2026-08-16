from __future__ import annotations

import base64
import io
import json
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from resume_assistant.agent import local_job_analysis, sanitize_job_analysis
from resume_assistant.documents import extract_text
from resume_assistant.llm import DeepSeekClient, LLMError
from resume_assistant.planner import local_plan, sanitize_plan, split_name
from resume_assistant.profile import heuristic_profile_from_text, normalize_profile
from resume_assistant.storage import ProfileStore


class ProfileTests(unittest.TestCase):
    def test_normalize_profile_drops_unknown_keys(self):
        result = normalize_profile({"unknown": "x", "basics": {"full_name": "  张明  ", "secret": "no"}})
        self.assertEqual(result["basics"]["full_name"], "张明")
        self.assertNotIn("secret", result["basics"])
        self.assertNotIn("unknown", result)

    def test_heuristic_extractor_keeps_high_confidence_facts(self):
        profile = heuristic_profile_from_text("张明\nzhang@example.com | +86 138 0000 0000\nGitHub: https://github.com/zhang\n技能：Python，产品设计")
        self.assertEqual(profile["basics"]["full_name"], "张明")
        self.assertEqual(profile["basics"]["email"], "zhang@example.com")
        self.assertEqual(profile["basics"]["github"], "https://github.com/zhang")
        self.assertEqual(profile["skills"], ["Python", "产品设计"])

    def test_name_split_handles_chinese_and_western_names(self):
        self.assertEqual(split_name("张明"), ("明", "张"))
        self.assertEqual(split_name("Ada Lovelace"), ("Ada", "Lovelace"))

    def test_store_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ProfileStore(str(Path(directory) / "profile.json"))
            saved = store.save({"basics": {"full_name": "Test User"}})
            self.assertEqual(saved, store.load())

    def test_v1_profile_migrates_to_complete_v2_fact_store(self):
        result = normalize_profile({
            "version": 1,
            "summary": "认真负责",
            "education": [{"school": "示例大学", "gpa": "3.8"}],
        })
        self.assertEqual(result["version"], 2)
        self.assertEqual(result["self_evaluation"], "认真负责")
        self.assertEqual(result["education"][0]["gpa"], "3.8")
        self.assertIn("research_results", result["education"][0])
        self.assertIn("internships", result)
        self.assertIn("competitions", result)

    def test_complete_local_extraction_preserves_contacts_and_resume_sections(self):
        text = """李明
邮箱：li@example.com
电话：138-0000-0000
微信：liming_ai
教育背景
示例大学 · 计算机科学
GPA：3.8/4.0
研究成果：发表人机交互论文
实习经历
示例科技｜产品实习生
负责用户研究
项目经历
智能简历助手
完成字段映射
比赛经历
全国大学生创新大赛
一等奖
技能特长：Python，用户研究
自我评价
严谨，重视事实"""
        profile = heuristic_profile_from_text(text)
        self.assertEqual(profile["basics"]["email"], "li@example.com")
        self.assertEqual(profile["basics"]["phone"], "13800000000")
        self.assertEqual(profile["basics"]["wechat"], "liming_ai")
        self.assertEqual(profile["education"][0]["gpa"], "3.8/4.0")
        self.assertTrue(profile["education"][0]["research_results"])
        self.assertTrue(profile["internships"])
        self.assertTrue(profile["projects"])
        self.assertTrue(profile["competitions"])
        self.assertIn("严谨", profile["self_evaluation"])
        self.assertEqual(profile["source_text"], text)

    def test_resume_section_synonyms_are_normalized_by_meaning(self):
        text = """李明
常用电子邮件：li@example.com
移动号码：13800000000
学历与教育
示例大学｜计算机科学
平均学分绩：3.9/4.0
科研产出
发表人机交互论文一篇
能力标签
Python、用户研究
个人陈述
严谨并关注事实"""
        profile = heuristic_profile_from_text(text)
        self.assertEqual(profile["basics"]["email"], "li@example.com")
        self.assertEqual(profile["basics"]["phone"], "13800000000")
        self.assertEqual(profile["education"][0]["school"], "示例大学")
        self.assertEqual(profile["education"][0]["major"], "计算机科学")
        self.assertEqual(profile["education"][0]["gpa"], "3.9/4.0")
        self.assertIn("发表人机交互论文一篇", profile["education"][0]["research_results"])
        self.assertEqual(profile["skills"], ["Python", "用户研究"])
        self.assertIn("严谨", profile["self_evaluation"])


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.profile = normalize_profile({
            "basics": {"full_name": "张明", "email": "zhang@example.com", "phone": "13800000000", "location": "上海"},
            "target": {"willing_to_relocate": "否"},
            "summary": "AI 产品经理",
            "skills": ["产品规划", "数据分析"],
            "education": [{"school": "示例大学", "degree": "本科", "major": "信息管理"}],
            "experience": [{"company": "示例科技", "title": "产品经理", "highlights": ["负责 AI 助手"]}],
        })

    def test_local_plan_maps_known_fields_and_leaves_unknown_blank(self):
        fields = [
            {"field_id": "a", "label": "姓名", "type": "text"},
            {"field_id": "b", "label": "Email address", "type": "email"},
            {"field_id": "c", "label": "为什么加入我们", "type": "textarea"},
            {"field_id": "d", "label": "密码", "type": "password"},
        ]
        plan = local_plan(self.profile, fields, {"title": "AI 产品经理", "text": "需要产品规划和数据分析"})
        mapped = {item["field_id"]: item["value"] for item in plan["items"]}
        self.assertEqual(mapped["a"], "张明")
        self.assertEqual(mapped["b"], "zhang@example.com")
        self.assertNotIn("c", mapped)
        self.assertNotIn("d", mapped)

    def test_sanitizer_removes_unknown_and_duplicate_ids(self):
        raw = {
            "items": [
                {"field_id": "a", "value": "one", "confidence": 2, "source": "profile"},
                {"field_id": "a", "value": "two", "confidence": 1, "source": "profile"},
                {"field_id": "x", "value": "secret", "confidence": 1, "source": "profile"},
            ]
        }
        clean = sanitize_plan(raw, [{"field_id": "a", "label": "姓名"}])
        self.assertEqual(len(clean["items"]), 1)
        self.assertEqual(clean["items"][0]["confidence"], 1.0)

    def test_field_types_identify_email_and_phone_without_exact_labels(self):
        fields = [
            {"field_id": "email", "label": "联系方式 A", "name": "contact_a", "type": "email"},
            {"field_id": "phone", "label": "联系方式 B", "name": "contact_b", "type": "tel"},
        ]
        plan = local_plan(self.profile, fields, {"title": "申请", "text": ""})
        mapped = {item["field_id"]: item["value"] for item in plan["items"]}
        self.assertEqual(mapped["email"], "zhang@example.com")
        self.assertEqual(mapped["phone"], "13800000000")

    def test_repeated_education_fields_use_matching_profile_index(self):
        profile = normalize_profile({
            "basics": {"full_name": "张明"},
            "education": [{"school": "第一大学"}, {"school": "第二大学"}],
        })
        fields = [
            {"field_id": "school-1", "label": "学校", "type": "text", "repeat_index": 0},
            {"field_id": "school-2", "label": "学校", "type": "text", "repeat_index": 1},
        ]
        plan = local_plan(profile, fields, {"title": "申请", "text": ""})
        mapped = {item["field_id"]: item["value"] for item in plan["items"]}
        self.assertEqual(mapped, {"school-1": "第一大学", "school-2": "第二大学"})

    def test_semantic_aliases_map_nonstandard_form_labels(self):
        profile = normalize_profile({
            "basics": {"email": "zhang@example.com", "phone": "13800000000"},
            "education": [{"school": "示例大学", "research_results": ["发表论文一篇"]}],
            "skills": ["Python", "用户研究"],
            "competitions": [{"name": "创新大赛", "award": "一等奖"}],
        })
        fields = [
            {"field_id": "mail", "label": "常用电子邮件", "type": "text"},
            {"field_id": "mobile", "label": "移动号码", "type": "text"},
            {"field_id": "institution", "label": "培养单位", "section": "学业信息", "type": "text"},
            {"field_id": "research", "label": "科研产出", "section": "学业信息", "type": "textarea"},
            {"field_id": "capabilities", "label": "能力标签", "type": "textarea"},
            {"field_id": "honor", "label": "荣誉名称", "section": "荣誉奖项", "type": "text"},
        ]
        plan = local_plan(profile, fields, {"title": "申请", "text": ""})
        mapped = {item["field_id"]: item["value"] for item in plan["items"]}
        self.assertEqual(mapped["mail"], "zhang@example.com")
        self.assertEqual(mapped["mobile"], "13800000000")
        self.assertEqual(mapped["institution"], "示例大学")
        self.assertEqual(mapped["research"], "发表论文一篇")
        self.assertEqual(mapped["capabilities"], "Python, 用户研究")
        self.assertEqual(mapped["honor"], "创新大赛")


class DocumentTests(unittest.TestCase):
    def test_docx_extraction_without_external_dependency(self):
        xml = b'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Hello resume</w:t></w:r></w:p></w:body></w:document>'
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("word/document.xml", xml)
        encoded = base64.b64encode(buffer.getvalue()).decode()
        self.assertEqual(extract_text("resume.docx", encoded), "Hello resume")

    def test_html_extraction_preserves_resume_structure_and_removes_active_content(self):
        html = b"""<!doctype html><html><head>
<style>.secret { display: none }</style><script>stealResume()</script></head><body>
<h1>Li Ming</h1><table><tr><th>Contact email</th><td><a href="mailto:li@example.com">Email me</a></td></tr></table>
<h2>Academic Background</h2><p>Example University</p>
<h2>Technical Skills</h2><ul><li>Python</li><li>User Research</li></ul>
</body></html>"""
        encoded = base64.b64encode(html).decode()
        text = extract_text("resume.html", encoded)
        self.assertIn("Li Ming", text)
        self.assertIn("Contact email | Email me li@example.com", text)
        self.assertIn("Academic Background\nExample University", text)
        self.assertIn("• Python", text)
        self.assertNotIn("stealResume", text)
        self.assertNotIn("display: none", text)


class LLMResponseTests(unittest.TestCase):
    def test_improve_profile_uses_original_resume_but_does_not_request_it_back(self):
        client = DeepSeekClient()
        profile = normalize_profile({"basics": {"full_name": "张明"}, "source_text": "完整 HTML 简历正文"})

        with mock.patch.object(client, "structured", return_value={}) as structured:
            client.improve_profile(profile)

        payload = json.loads(structured.call_args.args[1])
        schema = structured.call_args.args[2]
        self.assertEqual(payload["current_profile"]["source_text"], "完整 HTML 简历正文")
        self.assertNotIn("source_text", schema["properties"]["profile"]["properties"])

    def test_build_plan_keeps_bounded_original_resume_fallback(self):
        client = DeepSeekClient()
        profile = normalize_profile({
            "basics": {"full_name": "张明"},
            "source_text": "原始简历里的未归类事实",
        })

        with mock.patch.object(client, "structured", return_value={}) as structured:
            client.build_plan(profile, [], {"title": "申请页面"}, False)

        payload = json.loads(structured.call_args.args[1])
        self.assertEqual(payload["profile"]["source_text"], "原始简历里的未归类事实")

    def test_job_analysis_uses_fast_non_thinking_mode_and_compact_schema(self):
        client = DeepSeekClient()
        profile = normalize_profile({"basics": {"full_name": "张明"}, "skills": ["用户研究"]})
        with mock.patch.object(client, "structured", return_value={"matched_evidence": [], "factual_warnings": []}) as structured:
            client.analyze_job(profile, {"title": "产品经理", "description": "用户研究"})
        schema = structured.call_args.args[2]
        self.assertEqual(set(schema["properties"]), {"matched_evidence", "factual_warnings"})
        self.assertEqual(structured.call_args.args[4], client.fast_model)
        self.assertFalse(structured.call_args.kwargs["thinking"])
        self.assertEqual(structured.call_args.kwargs["timeout_seconds"], 45)
        self.assertEqual(structured.call_args.kwargs["max_tokens"], 3000)

    def test_extract_output_text_from_deepseek_shape(self):
        client = DeepSeekClient()
        payload = {"choices": [{"message": {"content": json.dumps({"ok": True})}}]}
        self.assertEqual(json.loads(client._extract_output_text(payload)), {"ok": True})

    def test_deepseek_request_uses_chat_completions_json_output(self):
        client = DeepSeekClient()
        client.api_key = "test-key"
        client.base_url = "https://api.deepseek.test"
        captured = {}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {"content": "{\"ok\": true}"}}]}).encode()

        def fake_open(request, timeout):
            captured["url"] = request.full_url
            captured["timeout"] = timeout
            captured["body"] = json.loads(request.data)
            return Response()

        schema = {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}
        with mock.patch("urllib.request.urlopen", fake_open):
            result = client.structured("输出测试对象。", "测试", schema, "test", "deepseek-v4-flash")

        self.assertEqual(result, {"ok": True})
        self.assertEqual(captured["url"], "https://api.deepseek.test/chat/completions")
        self.assertEqual(captured["body"]["response_format"], {"type": "json_object"})
        self.assertEqual(captured["body"]["thinking"], {"type": "disabled"})

    def test_deepseek_key_validation_sends_no_resume_content(self):
        client = DeepSeekClient(api_key="test-key")
        client.base_url = "https://api.deepseek.test"
        captured = {}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps({"data": [{"id": "deepseek-v4-flash"}]}).encode()

        def fake_open(request, timeout):
            captured["url"] = request.full_url
            captured["method"] = request.method
            captured["body"] = request.data
            captured["authorization"] = request.headers.get("Authorization")
            captured["timeout"] = timeout
            return Response()

        with mock.patch("urllib.request.urlopen", fake_open):
            models = client.validate_key()

        self.assertEqual(models, ["deepseek-v4-flash"])
        self.assertEqual(captured["url"], "https://api.deepseek.test/models")
        self.assertEqual(captured["method"], "GET")
        self.assertIsNone(captured["body"])
        self.assertEqual(captured["authorization"], "Bearer test-key")

    def test_deepseek_authentication_error_is_actionable_and_sanitized(self):
        client = DeepSeekClient(api_key="invalid-key")
        error = urllib.error.HTTPError(
            "https://api.deepseek.test/models",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"error":{"message":"Authentication Fails, key leaked-here"}}'),
        )
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(LLMError) as context:
                client.validate_key()
        self.assertEqual(context.exception.kind, "authentication")
        self.assertEqual(str(context.exception), "DeepSeek API Key 无效或已失效")
        self.assertNotIn("leaked-here", str(context.exception))


class JobEvidenceTests(unittest.TestCase):
    def test_local_analysis_returns_resume_evidence_for_job_requirements(self):
        profile = normalize_profile({
            "basics": {"full_name": "张明"},
            "skills": ["用户研究", "Python"],
            "projects": [{"name": "AI 助手", "highlights": ["完成 12 名用户的可用性测试"]}],
        })
        job = {"company": "示例", "title": "产品经理", "description": "需要用户研究、可用性测试和数据分析能力"}
        analysis = sanitize_job_analysis(local_job_analysis(profile, job), profile)
        evidence = [value["evidence"] for value in analysis["matched_evidence"]]
        self.assertIn("用户研究", evidence)
        self.assertIn("完成 12 名用户的可用性测试", evidence)

    def test_sanitizer_rejects_evidence_not_found_in_resume(self):
        profile = normalize_profile({"basics": {"full_name": "张明"}, "skills": ["用户研究"]})
        raw = local_job_analysis(profile, {"description": "用户研究"})
        raw["matched_evidence"].append({"requirement": "大模型", "evidence": "主导大模型平台建设", "source": "项目"})
        analysis = sanitize_job_analysis(raw, profile)
        self.assertNotIn("主导大模型平台建设", [value["evidence"] for value in analysis["matched_evidence"]])


if __name__ == "__main__":
    unittest.main()
