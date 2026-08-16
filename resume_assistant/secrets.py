from __future__ import annotations

import getpass
import os
import platform
import subprocess


class SecretStore:
    """Store the DeepSeek key outside the application database.

    The first desktop build targets macOS and uses the user's login Keychain.
    Environment variables remain supported for development and CI.
    """

    service = "io.jiantou.resume-assistant.deepseek"

    def __init__(self, account: str | None = None):
        self.account = account or getpass.getuser()

    @property
    def supported(self) -> bool:
        return platform.system() == "Darwin" and os.path.isfile("/usr/bin/security")

    def load(self) -> str:
        configured = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if configured:
            return configured
        if not self.supported:
            return ""
        result = subprocess.run(
            [
                "/usr/bin/security",
                "find-generic-password",
                "-a",
                self.account,
                "-s",
                self.service,
                "-w",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else ""

    def save(self, value: str) -> None:
        secret = value.strip()
        if not self.supported:
            raise ValueError("当前系统暂不支持安全保存，请使用 DEEPSEEK_API_KEY 环境变量")
        if not secret:
            subprocess.run(
                [
                    "/usr/bin/security",
                    "delete-generic-password",
                    "-a",
                    self.account,
                    "-s",
                    self.service,
                ],
                capture_output=True,
                timeout=5,
                check=False,
            )
            return
        result = subprocess.run(
            [
                "/usr/bin/security",
                "add-generic-password",
                "-U",
                "-a",
                self.account,
                "-s",
                self.service,
                "-w",
                secret,
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode != 0:
            raise ValueError("无法写入 macOS 钥匙串")
