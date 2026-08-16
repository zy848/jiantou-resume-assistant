#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import parse_qs, urlparse

from resume_assistant.agent import local_job_analysis, sanitize_job_analysis
from resume_assistant.database import AppDatabase
from resume_assistant.documents import extract_text, normalize_text_input
from resume_assistant.llm import DeepSeekClient, LLMError
from resume_assistant.planner import local_plan, sanitize_plan
from resume_assistant.profile import heuristic_profile_from_text, normalize_profile
from resume_assistant.secrets import SecretStore
from resume_assistant.storage import ProfileStore


ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "web"
MAX_BODY = 12 * 1024 * 1024


class Application:
    def __init__(self):
        self.secrets = SecretStore()
        saved_key = self.secrets.load()
        if saved_key and not os.environ.get("DEEPSEEK_API_KEY"):
            os.environ["DEEPSEEK_API_KEY"] = saved_key
        self.store = ProfileStore()
        self.database = AppDatabase()
        self.llm = DeepSeekClient()
        self.llm_status = "configured" if self.llm.available else "missing"
        self.llm_error = ""

    def _llm_can_run(self) -> bool:
        return self.llm.available and self.llm_status != "invalid"

    def _record_llm_failure(self, exc: LLMError) -> None:
        if exc.kind == "authentication":
            self.llm_status = "invalid"
            self.llm_error = "API Key 无效或已失效"

    def _fallback_warning(self, task: str, exc: LLMError) -> str:
        self._record_llm_failure(exc)
        if exc.kind == "authentication":
            return f"DeepSeek API Key 无效，本次已使用本地{task}。请前往设置验证并保存新 Key。"
        return f"DeepSeek 暂时不可用，本次已使用本地{task}：{exc}"

    def health(self) -> Dict[str, Any]:
        profile = self.store.load()
        return {
            "ok": True,
            "version": "0.7.2",
            "llm_enabled": self._llm_can_run(),
            "llm_configured": self.llm.available,
            "llm_status": self.llm_status,
            "llm_error": self.llm_error,
            "model": self.llm.model if self.llm.available else "local-fallback",
            "profile_ready": bool(profile.get("basics", {}).get("full_name") or profile.get("source_text")),
            "database_ready": True,
            "keychain_supported": self.secrets.supported,
        }

    def save_deepseek_key(self, key: str) -> Dict[str, Any]:
        secret = key.strip()
        if not secret:
            self.secrets.save("")
            os.environ.pop("DEEPSEEK_API_KEY", None)
            self.llm = DeepSeekClient()
            self.llm_status = "missing"
            self.llm_error = ""
            return {
                "saved": False,
                "model": "local-fallback",
                "keychain_supported": self.secrets.supported,
            }

        candidate = DeepSeekClient(api_key=secret)
        try:
            candidate.validate_key()
        except LLMError as exc:
            raise ValueError(f"验证失败：{exc}。请检查后重新输入。") from exc
        self.secrets.save(secret)
        os.environ["DEEPSEEK_API_KEY"] = secret
        self.llm = candidate
        self.llm_status = "ready"
        self.llm_error = ""
        return {
            "saved": True,
            "model": self.llm.model,
            "keychain_supported": self.secrets.supported,
        }

    def import_text(self, text: str) -> Dict[str, Any]:
        text = normalize_text_input(text)
        text = text.strip()
        if not text:
            raise ValueError("简历内容不能为空")
        warning = ""
        if self._llm_can_run():
            try:
                profile = self.llm.parse_resume(text)
                mode = "llm"
            except LLMError as exc:
                profile = heuristic_profile_from_text(text)
                mode = "local-fallback"
                warning = self._fallback_warning("基础解析", exc)
        else:
            profile = heuristic_profile_from_text(text)
            mode = "local-fallback"
            warning = "未配置 API Key，当前使用本地同义词与结构规则提取；已保留完整原文，请核对复杂经历。"
        return {"profile": self.store.save(profile), "mode": mode, "warning": warning}

    def import_file(self, filename: str, encoded: str) -> Dict[str, Any]:
        return self.import_text(extract_text(filename, encoded))

    def improve_profile(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        profile = normalize_profile(candidate)
        if not (profile.get("basics", {}).get("full_name") or profile.get("source_text")):
            raise ValueError("请先导入一份简历，再使用 AI 完善")
        if not self._llm_can_run():
            message = "DeepSeek API Key 无效，请前往设置验证并保存新 Key" if self.llm_status == "invalid" else "请先在设置中配置 DeepSeek API Key"
            raise ValueError(message)
        try:
            raw = self.llm.improve_profile(profile)
        except LLMError as exc:
            self._record_llm_failure(exc)
            if exc.kind == "authentication":
                raise ValueError("DeepSeek API Key 无效，请前往设置验证并保存新 Key") from exc
            raise ValueError(f"DeepSeek 完善失败：{exc}") from exc
        proposed = normalize_profile(raw.get("profile", {}))
        proposed["source_text"] = profile.get("source_text", "")

        # Non-empty identity and compliance facts are user-owned anchors. AI can
        # complete blanks from the source, but cannot silently replace them.
        for section in ("basics", "target"):
            for key, value in profile.get(section, {}).items():
                if value not in ("", None, []):
                    proposed[section][key] = value

        protected = {
            "education": ("school", "degree", "major", "location", "start_date", "end_date", "gpa", "rank"),
            "internships": ("company", "title", "location", "start_date", "end_date", "current"),
            "experience": ("company", "title", "location", "start_date", "end_date", "current"),
            "projects": ("name", "role", "start_date", "end_date", "url"),
            "competitions": ("name", "role", "level", "award", "organizer", "date"),
        }
        for section, keys in protected.items():
            current_items = profile.get(section, [])
            proposed_items = proposed.get(section, [])
            for index in range(min(len(current_items), len(proposed_items))):
                for key in keys:
                    value = current_items[index].get(key)
                    if value not in ("", None, []):
                        proposed_items[index][key] = value

        for skill in profile.get("skills", []):
            if skill and skill not in proposed["skills"]:
                proposed["skills"].append(skill)

        return {
            "profile": proposed,
            "improvements": [str(value)[:500] for value in raw.get("improvements", []) if str(value).strip()][:20],
            "missing_questions": [str(value)[:500] for value in raw.get("missing_questions", []) if str(value).strip()][:6],
            "warnings": [str(value)[:500] for value in raw.get("warnings", []) if str(value).strip()][:10],
            "mode": "deepseek",
        }

    def plan(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        fields = payload.get("fields", [])
        page = payload.get("page", {})
        job_id = str(payload.get("job_id", "")).strip()
        optimize = bool(payload.get("optimize", False))
        if not isinstance(fields, list) or not isinstance(page, dict):
            raise ValueError("页面字段格式无效")
        linked_job = None
        if job_id:
            linked_job = self.database.get_job(job_id)
            page = dict(page)
            page["text"] = f"{linked_job.get('description', '')}\n\n{page.get('text', '')}"
            page["title"] = f"{linked_job.get('company', '')} {linked_job.get('title', '')}".strip() or page.get("title", "")
        profile = self.store.load()
        if not (profile.get("basics", {}).get("full_name") or profile.get("source_text")):
            raise ValueError("请先在本地设置页导入简历")

        warning = ""
        if self._llm_can_run():
            try:
                result = self.llm.build_plan(profile, fields, page, optimize)
                mode = "llm"
            except LLMError as exc:
                result = local_plan(profile, fields, page)
                mode = "local-fallback"
                warning = self._fallback_warning("基础映射", exc)
        else:
            result = local_plan(profile, fields, page)
            mode = "local-fallback"
        clean = sanitize_plan(result, fields, profile)
        if warning:
            clean["warnings"].append(warning)
        clean["mode"] = mode
        clean["linked_job_id"] = job_id
        if linked_job and clean["items"]:
            self.database.save_application(job_id, "ready", str(linked_job.get("application_notes", "")))
        return clean

    def create_job(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {"job": self.database.create_job(payload)}

    def open_external_url(self, value: str) -> Dict[str, Any]:
        url = value.strip()
        parsed = urlparse(url)
        if len(url) > 2048 or parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("岗位链接无效，只支持 HTTP(S) 地址")
        try:
            if sys.platform == "darwin":
                subprocess.run(
                    ["/usr/bin/open", url],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            elif not webbrowser.open_new_tab(url):
                raise OSError("系统浏览器不可用")
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("无法打开系统浏览器，请复制岗位链接后手动打开") from exc
        return {"opened": True, "url": url}

    def analyze_job(self, job_id: str) -> Dict[str, Any]:
        if not job_id:
            raise ValueError("缺少岗位 ID")
        job = self.database.get_job(job_id)
        profile = self.store.load()
        if not (profile.get("basics", {}).get("full_name") or profile.get("source_text")):
            raise ValueError("请先导入并确认 AI 在线简历")
        warning = ""
        if self._llm_can_run():
            try:
                raw = self.llm.analyze_job(profile, job)
                mode = "deepseek"
            except LLMError as exc:
                raw = local_job_analysis(profile, job)
                mode = "local-fallback"
                warning = self._fallback_warning("岗位匹配", exc)
        else:
            raw = local_job_analysis(profile, job)
            mode = "local-fallback"
            if self.llm_status == "invalid":
                warning = "DeepSeek API Key 无效，本次已使用本地岗位匹配。请前往设置验证并保存新 Key。"
        analysis = sanitize_job_analysis(raw, profile)
        updated = self.database.save_analysis(job_id, analysis, mode)
        return {"job": updated, "analysis": analysis, "mode": mode, "warning": warning}


APP = Application()


class Handler(BaseHTTPRequestHandler):
    server_version = "ResumeAssistant/0.1"

    def log_message(self, format_string: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {format_string % args}")

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin", "")
        return (
            not origin
            or origin.startswith("chrome-extension://")
            or origin.startswith("http://127.0.0.1:")
            or origin.startswith("http://localhost:")
            or origin == "tauri://localhost"
            or origin == "http://tauri.localhost"
        )

    def _cors(self) -> None:
        origin = self.headers.get("Origin", "")
        if origin and self._origin_allowed():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _json(self, payload: Dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > MAX_BODY:
            raise ValueError("请求内容为空或过大")
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("请求不是有效 JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("请求必须是 JSON 对象")
        return payload

    def do_OPTIONS(self) -> None:
        if not self._origin_allowed():
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path == "/api/health":
            self._json(APP.health())
            return
        if path == "/api/profile":
            self._json({"profile": APP.store.load()})
            return
        if path == "/api/dashboard":
            self._json(APP.database.dashboard())
            return
        if path == "/api/jobs":
            job_id = str(query.get("id", [""])[0])
            self._json({"job": APP.database.get_job(job_id)} if job_id else {"jobs": APP.database.list_jobs()})
            return
        self._serve_static(path)

    def do_POST(self) -> None:
        if not self._origin_allowed():
            self._json({"error": "不允许的请求来源"}, HTTPStatus.FORBIDDEN)
            return
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
            if path == "/api/profile":
                result = {"profile": APP.store.save(normalize_profile(payload.get("profile")))}
            elif path == "/api/profile/import":
                result = APP.import_text(str(payload.get("text", "")))
            elif path == "/api/profile/import-file":
                result = APP.import_file(str(payload.get("filename", "")), str(payload.get("content", "")))
            elif path == "/api/profile/improve":
                result = APP.improve_profile(payload.get("profile", {}))
            elif path == "/api/plan":
                result = APP.plan(payload)
            elif path == "/api/jobs/create":
                result = APP.create_job(payload)
            elif path == "/api/jobs/delete":
                result = APP.database.delete_job(str(payload.get("job_id", "")))
            elif path == "/api/open-url":
                result = APP.open_external_url(str(payload.get("url", "")))
            elif path == "/api/jobs/analyze":
                result = APP.analyze_job(str(payload.get("job_id", "")))
            elif path == "/api/settings/deepseek":
                result = APP.save_deepseek_key(str(payload.get("api_key", "")))
            elif path == "/api/applications/save":
                result = {
                    "job": APP.database.save_application(
                        str(payload.get("job_id", "")),
                        str(payload.get("status", "")),
                        str(payload.get("notes", "")),
                    )
                }
            else:
                self._json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)
                return
            self._json(result)
        except ValueError as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._json({"error": f"服务内部错误: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _serve_static(self, path: str) -> None:
        relative = "index.html" if path in {"", "/"} else path.lstrip("/")
        requested = (WEB_ROOT / relative).resolve()
        try:
            requested.relative_to(WEB_ROOT.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not requested.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = requested.read_bytes()
        mime = mimetypes.guess_type(requested.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime}; charset=utf-8" if mime.startswith("text/") or mime == "application/javascript" else mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="本地简历投递助手服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("RESUME_ASSISTANT_PORT", "8765")))
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    parent_pid_text = os.environ.get("RESUME_ASSISTANT_PARENT_PID", "").strip()
    if parent_pid_text.isdigit():
        parent_pid = int(parent_pid_text)

        def stop_when_desktop_exits() -> None:
            while True:
                try:
                    os.kill(parent_pid, 0)
                except OSError:
                    os._exit(0)
                time.sleep(0.5)

        threading.Thread(target=stop_when_desktop_exits, daemon=True).start()
    print(f"简历投递助手已启动：http://{args.host}:{args.port}")
    print("按 Ctrl+C 停止。浏览器扩展不会自动提交申请。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
