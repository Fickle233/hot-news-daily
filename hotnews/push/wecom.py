"""企业微信推送。

两条通路，按可用性自动选择：

1. **群机器人 webhook**（``WECOM_WEBHOOK_URL``）——最省事，适合放到
   GitHub Actions 里跑，密钥只存在 runner 环境变量里。
2. **wecom-cli 单聊**（本机已授权的 CLI）——能把消息发给自己，
   ``wecom-cli identity whoami`` 取授权人 ID 当 chat_id。

个人微信没有开放的机器人接口，所以「推到微信」实际是推到企业微信，
消息会同步出现在微信里。
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess

from .. import net

log = logging.getLogger(__name__)


def _mask(text: str) -> str:
    """日志里绝不能出现完整密钥/ID。"""
    if len(text) <= 8:
        return "***"
    return text[:4] + "***" + text[-2:]


def send_webhook(content: str, url: str | None = None) -> bool:
    url = url or os.getenv("WECOM_WEBHOOK_URL", "")
    if not url:
        return False
    payload = {"msgtype": "markdown", "markdown": {"content": content}}
    try:
        resp = net.session().post(url, json=payload, timeout=20)
        data = resp.json()
    except Exception as exc:  # 网络或返回非 JSON
        log.error("webhook 推送失败：%s", exc)
        return False
    if data.get("errcode") == 0:
        log.info("webhook 推送成功（%s）", _mask(url))
        return True
    log.error("webhook 返回错误：%s", data)
    return False


def resolve_chat_id() -> str:
    """chat_id 优先取环境变量，否则问 CLI 要授权人 ID。"""
    env = os.getenv("WECOM_CHAT_ID")
    if env:
        return env
    exe = shutil.which("wecom-cli")
    if not exe:
        return ""
    try:
        out = subprocess.run(
            [exe, "identity", "whoami"], capture_output=True, text=True, timeout=30
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("调用 wecom-cli 失败：%s", exc)
        return ""
    match = re.search(r'"user_?id"\s*:\s*"([^"]+)"', out)
    return match.group(1) if match else ""


def send_via_cli(content: str, chat_id: str = "") -> bool:
    exe = shutil.which("wecom-cli")
    if not exe:
        log.info("未检测到 wecom-cli，跳过单聊推送")
        return False
    chat_id = chat_id or resolve_chat_id()
    if not chat_id:
        log.error("拿不到 chat_id，无法发送")
        return False

    payload = json.dumps(
        {"chat_id": chat_id, "msg_type": "markdown", "markdown": {"content": content}},
        ensure_ascii=False,
    )
    try:
        proc = subprocess.run(
            [exe, "message", "aibot", "send", "--json", payload],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.error("wecom-cli 执行失败：%s", exc)
        return False

    out = (proc.stdout or "") + (proc.stderr or "")
    if '"success":true' in out.replace(" ", "") or '"errcode":0' in out.replace(" ", ""):
        log.info("单聊推送成功（chat_id %s）", _mask(chat_id))
        return True
    log.error("单聊推送失败：%s", out.strip()[:300])
    return False


def send(chunks: list[str], via: str = "auto", chat_id: str = "") -> int:
    """按顺序发送多段消息，返回成功条数。"""
    if via not in {"auto", "webhook", "cli"}:
        raise ValueError(f"未知推送通道：{via}")

    ok = 0
    for idx, chunk in enumerate(chunks, 1):
        sent = False
        if via in {"auto", "webhook"} and os.getenv("WECOM_WEBHOOK_URL"):
            sent = send_webhook(chunk)
        if not sent and via in {"auto", "cli"}:
            sent = send_via_cli(chunk, chat_id)
        if sent:
            ok += 1
        else:
            log.error("第 %d/%d 段发送失败", idx, len(chunks))
    return ok
