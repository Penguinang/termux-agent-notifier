#!/usr/bin/env python3
"""
Server-side agent hook notifier.

Reads an agent hook event JSON from stdin, normalizes it, then sends it through
an SSH reverse tunnel to a Termux-side receiver.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Notification:
    title: str
    content: str
    event: str
    agent: str
    priority: str = "default"
    notification_id: str = "agent-status"
    icon: str | None = None
    group: str | None = "agent"
    channel: str | None = None
    sound: bool = False
    vibrate: str | None = None
    ongoing: bool = False
    alert_once: bool = True
    action: str | None = None
    button1: str | None = None
    button1_action: str | None = None
    button2: str | None = None
    button2_action: str | None = None
    button3: str | None = None
    button3_action: str | None = None
    image_path: str | None = None

    def to_json(self) -> str:
        data = {
            "title": self.title,
            "content": self.content,
            "event": self.event,
            "agent": self.agent,
            "priority": self.priority,
            "id": self.notification_id,
            "icon": self.icon,
            "group": self.group,
            "channel": self.channel,
            "sound": self.sound,
            "vibrate": self.vibrate,
            "ongoing": self.ongoing,
            "alert_once": self.alert_once,
            "action": self.action,
            "button1": self.button1,
            "button1_action": self.button1_action,
            "button2": self.button2,
            "button2_action": self.button2_action,
            "button3": self.button3,
            "button3_action": self.button3_action,
            "image_path": self.image_path,
        }
        return json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False)


class BaseAdapter:
    name = "generic"

    def normalize(self, event: dict[str, Any]) -> Notification | None:
        event_name = str(event.get("hook_event_name") or event.get("event") or "event")
        cwd = event.get("cwd") or event.get("project_dir") or os.getcwd()
        project = Path(str(cwd)).name or "project"

        return Notification(
            title=f"{self.name}: {event_name}",
            content=f"{project} updated",
            event=event_name,
            agent=self.name,
        )


class ClaudeAdapter(BaseAdapter):
    name = "claude"

    def extract_content(self, event: dict[str, Any], fallback: str) -> str:
        candidates = [
            event.get("message"),
            event.get("notification"),
            event.get("last_assistant_message"),
            event.get("last-assistant-message"),
            event.get("response"),
            event.get("result"),
            event.get("summary"),
        ]
        for value in candidates:
            if isinstance(value, str) and value.strip():
                return value.strip()

        transcript = event.get("transcript")
        if isinstance(transcript, list):
            for item in reversed(transcript):
                if not isinstance(item, dict):
                    continue
                role = item.get("role")
                content = item.get("content")
                if role == "assistant" and isinstance(content, str) and content.strip():
                    return content.strip()

        return fallback

    def build_notification(
        self,
        *,
        project: str,
        event_name: str,
        content: str,
    ) -> Notification:
        return Notification(
            title=f"Claude · {project}",
            content=content,
            event=event_name,
            agent=self.name,
            priority="max",
            notification_id=f"claude-{project}",
            group="agent",
            channel="agent-alerts",
            sound=True,
            vibrate="500,300,500",
            alert_once=False,
            button1="Open",
            button1_action="~/.agent-alert/bin/open-termux",
        )

    def normalize(self, event: dict[str, Any]) -> Notification | None:
        event_name = str(event.get("hook_event_name") or "")
        cwd = event.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        project = Path(str(cwd)).name or "project"

        if event_name == "Notification":
            message = self.extract_content(event, "Claude needs attention")
            return self.build_notification(project=project, event_name=event_name, content=message)

        if event_name == "Stop":
            message = self.extract_content(event, "Response finished")
            return self.build_notification(project=project, event_name=event_name, content=message)

        return None


class CodexAdapter(BaseAdapter):
    name = "codex"

    def normalize(self, event: dict[str, Any]) -> Notification | None:
        event_name = str(event.get("event") or event.get("type") or "event")
        cwd = event.get("cwd") or event.get("project_dir") or os.getcwd()
        project = Path(str(cwd)).name or "project"
        message = str(
            event.get("message")
            or event.get("summary")
            or event.get("last-assistant-message")
            or event.get("last_assistant_message")
            or "Codex updated"
        )

        return Notification(
            title=f"Codex · {project}",
            content=message,
            event=event_name,
            agent=self.name,
            priority="max",
            notification_id=f"codex-{project}",
            group="agent",
            channel="agent-alerts",
            sound=True,
            vibrate="500,300,500",
            alert_once=False,
            button1="Open",
            button1_action="~/.agent-alert/bin/open-termux",
        )


ADAPTERS: dict[str, BaseAdapter] = {
    "claude": ClaudeAdapter(),
    "codex": CodexAdapter(),
    "generic": BaseAdapter(),
}


def load_config(path: str | None) -> dict[str, Any]:
    if not path:
        path = os.environ.get("AGENT_NOTIFY_CONFIG", "~/.config/agent-notify/config.json")
    config_path = Path(path).expanduser()
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise SystemExit("config JSON must be an object")
    return data


def resolve_phone(config: dict[str, Any], phone: str | None) -> dict[str, Any]:
    phones = config.get("phones") if isinstance(config.get("phones"), dict) else {}
    selected = phone or os.environ.get("AGENT_NOTIFY_PHONE") or config.get("default_phone")
    if selected and selected in phones and isinstance(phones[selected], dict):
        return phones[selected]
    if selected and selected not in phones:
        raise SystemExit(f"unknown phone profile: {selected}")
    return {}


def load_event(raw_arg: str | None = None) -> dict[str, Any]:
    raw = raw_arg or sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid hook JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise SystemExit("hook JSON must be an object")
    return parsed


def detect_agent(event: dict[str, Any], requested: str) -> str:
    if requested != "auto":
        return requested
    if "hook_event_name" in event or "CLAUDE_PROJECT_DIR" in os.environ:
        return "claude"
    if str(event.get("agent", "")).lower() == "codex":
        return "codex"
    return "generic"


def send_over_ssh(payload: str, args: argparse.Namespace, phone_config: dict[str, Any]) -> None:
    target = (
        args.target
        or os.environ.get("AGENT_NOTIFY_PHONE_TARGET")
        or phone_config.get("target")
        or "127.0.0.1"
    )
    user = (
        args.user
        or os.environ.get("AGENT_NOTIFY_PHONE_USER")
        or phone_config.get("user")
        or "termux_user"
    )
    port = str(
        args.port
        or os.environ.get("AGENT_NOTIFY_PHONE_PORT")
        or phone_config.get("port")
        or "18022"
    )
    remote_command = (
        args.remote_command
        or os.environ.get("AGENT_NOTIFY_REMOTE_COMMAND")
        or phone_config.get("remote_command")
        or "~/.agent-alert/bin/agent-phone-notify"
    )
    known_hosts = (
        args.known_hosts
        or os.environ.get("AGENT_NOTIFY_KNOWN_HOSTS")
        or phone_config.get("known_hosts")
    )
    strict_host_key_checking = (
        args.strict_host_key_checking
        or os.environ.get("AGENT_NOTIFY_STRICT_HOST_KEY_CHECKING")
        or phone_config.get("strict_host_key_checking")
    )

    destination = f"{user}@{target}" if user else target
    cmd = [
        "ssh",
        "-p",
        port,
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=5",
    ]
    if strict_host_key_checking:
        cmd.extend(["-o", f"StrictHostKeyChecking={strict_host_key_checking}"])
    if known_hosts:
        cmd.extend(["-o", f"UserKnownHostsFile={known_hosts}"])
    cmd.extend([destination, remote_command])
    subprocess.run(cmd, input=payload, text=True, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", default=os.environ.get("AGENT_NOTIFY_AGENT", "auto"))
    parser.add_argument("--target")
    parser.add_argument("--user")
    parser.add_argument("--port", type=int)
    parser.add_argument("--phone")
    parser.add_argument("--config")
    parser.add_argument("--remote-command")
    parser.add_argument("--known-hosts")
    parser.add_argument("--strict-host-key-checking")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("event_json", nargs="?")
    args = parser.parse_args()

    config = load_config(args.config)
    phone_config = resolve_phone(config, args.phone)
    event = load_event(args.event_json)
    agent = detect_agent(event, args.agent)
    adapter = ADAPTERS.get(agent, ADAPTERS["generic"])
    notification = adapter.normalize(event)

    if notification is None:
        return 0

    payload = notification.to_json()
    if args.dry_run:
        print(payload)
        return 0

    try:
        send_over_ssh(payload, args, phone_config)
    except (OSError, subprocess.CalledProcessError, socket.timeout) as exc:
        print(f"agent notify failed: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
