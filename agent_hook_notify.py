#!/usr/bin/env python3
"""
Server-side agent hook notifier.

Reads an agent hook event JSON from stdin or argv, normalizes it, then sends it
to a host receiver over SSH or a local command.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


AGENT_NOTIFY_HOME = "~/.agent-notify"
HOST_RECEIVER_COMMAND = f"{AGENT_NOTIFY_HOME}/bin/agent-host-notify --receiver auto"
TERMUX_OPEN_COMMAND = f"{AGENT_NOTIFY_HOME}/bin/open-termux"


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
    project: str | None = None
    cwd: str | None = None
    timestamp: str | None = None
    summary: str | None = None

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
            "project": self.project,
            "cwd": self.cwd,
            "timestamp": self.timestamp,
            "summary": self.summary,
        }
        return json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False)


def now_label() -> str:
    return datetime.now().strftime("%H:%M")


def clean_message(value: Any, fallback: str) -> str:
    if isinstance(value, str) and value.strip():
        return " ".join(value.strip().split())
    return fallback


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
            project=project,
            cwd=str(cwd),
            timestamp=now_label(),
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
            content=clean_message(content, "Claude updated"),
            event=event_name,
            agent=self.name,
            priority="max",
            notification_id=f"claude-{project}",
            group="agent",
            channel=None,
            sound=True,
            vibrate="500,300,500",
            alert_once=False,
            button1="Open",
            button1_action=TERMUX_OPEN_COMMAND,
            project=project,
            cwd=str(Path.cwd()),
            timestamp=now_label(),
            summary=clean_message(content, "Claude updated"),
        )

    def normalize(self, event: dict[str, Any]) -> Notification | None:
        event_name = str(event.get("hook_event_name") or "")
        cwd = event.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        project = Path(str(cwd)).name or "project"

        if event_name == "Notification":
            message = self.extract_content(event, "Claude needs attention")
            notification = self.build_notification(project=project, event_name=event_name, content=message)
            notification.cwd = str(cwd)
            return notification

        if event_name == "Stop":
            message = self.extract_content(event, "Response finished")
            notification = self.build_notification(project=project, event_name=event_name, content=message)
            notification.cwd = str(cwd)
            return notification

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
            content=clean_message(message, "Codex updated"),
            event=event_name,
            agent=self.name,
            priority="max",
            notification_id=f"codex-{project}",
            group="agent",
            channel=None,
            sound=True,
            vibrate="500,300,500",
            alert_once=False,
            button1="Open",
            button1_action=TERMUX_OPEN_COMMAND,
            project=project,
            cwd=str(cwd),
            timestamp=now_label(),
            summary=clean_message(message, "Codex updated"),
        )


class CocoAdapter(BaseAdapter):
    name = "coco"

    def normalize(self, event: dict[str, Any]) -> Notification | None:
        event_name = str(event.get("event") or event.get("type") or event.get("hook_event_name") or "event")
        cwd = event.get("cwd") or event.get("project_dir") or event.get("workspace") or os.getcwd()
        project = Path(str(cwd)).name or "project"
        message = str(
            event.get("message")
            or event.get("summary")
            or event.get("result")
            or event.get("response")
            or event.get("last_assistant_message")
            or event.get("last-assistant-message")
            or "Coco updated"
        )

        return Notification(
            title=f"Coco · {project}",
            content=clean_message(message, "Coco updated"),
            event=event_name,
            agent=self.name,
            priority="max",
            notification_id=f"coco-{project}",
            group="agent",
            channel=None,
            sound=True,
            vibrate="500,300,500",
            alert_once=False,
            button1="Open",
            button1_action=TERMUX_OPEN_COMMAND,
            project=project,
            cwd=str(cwd),
            timestamp=now_label(),
            summary=clean_message(message, "Coco updated"),
        )


ADAPTERS: dict[str, BaseAdapter] = {
    "claude": ClaudeAdapter(),
    "codex": CodexAdapter(),
    "coco": CocoAdapter(),
    "generic": BaseAdapter(),
}


def load_config(path: str | None) -> dict[str, Any]:
    if not path:
        path = os.environ.get("AGENT_NOTIFY_CONFIG", f"{AGENT_NOTIFY_HOME}/config.json")
    config_path = Path(path).expanduser()
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise SystemExit("config JSON must be an object")
    return data


def runtime_config_path(path: str | None = None) -> Path:
    selected = path or os.environ.get("AGENT_NOTIFY_RUNTIME_CONFIG", f"{AGENT_NOTIFY_HOME}/runtime.json")
    return Path(selected).expanduser()


def load_runtime_config(path: str | None = None) -> dict[str, Any]:
    selected = runtime_config_path(path)
    if not selected.exists():
        return {}
    with selected.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise SystemExit("runtime config JSON must be an object")
    return data


def merge_runtime_config(config: dict[str, Any], runtime: dict[str, Any]) -> dict[str, Any]:
    if not runtime:
        return config

    merged = dict(config)
    hosts = dict(config.get("hosts", {})) if isinstance(config.get("hosts"), dict) else {}
    runtime_hosts = runtime.get("hosts") if isinstance(runtime.get("hosts"), dict) else {}
    hosts.update(runtime_hosts)
    merged["hosts"] = hosts

    if runtime.get("default_host"):
        merged["default_host"] = runtime["default_host"]
        merged["_runtime_default_host"] = runtime["default_host"]
    return merged


def resolve_host(config: dict[str, Any], host: str | None) -> dict[str, Any]:
    hosts: dict[str, Any] = {}
    if isinstance(config.get("hosts"), dict):
        hosts.update(config["hosts"])
    if isinstance(config.get("phones"), dict):
        hosts.update(config["phones"])
    selected = (
        host
        or config.get("_runtime_default_host")
        or os.environ.get("AGENT_NOTIFY_HOST")
        or os.environ.get("AGENT_NOTIFY_PHONE")
        or config.get("default_host")
        or config.get("default_phone")
    )
    if selected and selected in hosts and isinstance(hosts[selected], dict):
        return hosts[selected]
    if selected and selected not in hosts:
        raise SystemExit(f"unknown host profile: {selected}")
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
    if str(event.get("agent", "")).lower() == "coco":
        return "coco"
    return "generic"


def send_local(payload: str, command: str) -> None:
    subprocess.run(command, input=payload, text=True, shell=True, check=True)


def send_over_ssh(payload: str, args: argparse.Namespace, host_config: dict[str, Any]) -> None:
    # Runtime/static host config must beat stale AGENT_NOTIFY_* inherited by
    # already-running tmux/agent processes. CLI args remain the explicit override.
    target = (
        args.target
        or host_config.get("target")
        or os.environ.get("AGENT_NOTIFY_HOST_TARGET")
        or os.environ.get("AGENT_NOTIFY_PHONE_TARGET")
        or "127.0.0.1"
    )
    user = (
        args.user
        or host_config.get("user")
        or os.environ.get("AGENT_NOTIFY_HOST_USER")
        or os.environ.get("AGENT_NOTIFY_PHONE_USER")
        or "termux_user"
    )
    port = str(
        args.port
        or host_config.get("port")
        or os.environ.get("AGENT_NOTIFY_HOST_PORT")
        or os.environ.get("AGENT_NOTIFY_PHONE_PORT")
        or "18022"
    )
    remote_command = (
        args.remote_command
        or host_config.get("remote_command")
        or os.environ.get("AGENT_NOTIFY_REMOTE_COMMAND")
        or HOST_RECEIVER_COMMAND
    )
    known_hosts = (
        args.known_hosts
        or host_config.get("known_hosts")
        or os.environ.get("AGENT_NOTIFY_KNOWN_HOSTS")
    )
    strict_host_key_checking = (
        args.strict_host_key_checking
        or host_config.get("strict_host_key_checking")
        or os.environ.get("AGENT_NOTIFY_STRICT_HOST_KEY_CHECKING")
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


def retry_delays() -> list[int]:
    raw = os.environ.get("AGENT_NOTIFY_RETRY_DELAYS")
    if raw:
        return [int(part.strip()) for part in raw.split(",") if part.strip()]
    return [20, 60, 300, 900, 1800]


def retryable_error(exc: BaseException) -> bool:
    if isinstance(exc, OSError):
        return True
    if isinstance(exc, socket.timeout):
        return True
    if isinstance(exc, subprocess.CalledProcessError):
        return exc.returncode == 255
    return False


def send_with_retries(payload: str, args: argparse.Namespace, host_config: dict[str, Any]) -> None:
    delays = retry_delays()
    max_retries = int(os.environ.get("AGENT_NOTIFY_MAX_RETRIES", str(len(delays))))
    delays = delays[:max_retries]
    attempt = 0
    while True:
        try:
            send_notification_once(payload, args, host_config)
            return
        except (OSError, subprocess.CalledProcessError, socket.timeout) as exc:
            if attempt >= len(delays) or not retryable_error(exc):
                raise
            delay = delays[attempt]
            attempt += 1
            print(f"agent notify failed, retry {attempt}/{len(delays)} in {delay}s: {exc}", file=sys.stderr)
            time.sleep(delay)


def send_notification_once(payload: str, args: argparse.Namespace, host_config: dict[str, Any]) -> None:
    transport = args.transport or host_config.get("transport") or os.environ.get("AGENT_NOTIFY_TRANSPORT") or "ssh"
    if transport == "ssh":
        send_over_ssh(payload, args, host_config)
        return
    if transport == "local":
        command = (
            args.local_command
            or host_config.get("command")
            or host_config.get("local_command")
            or os.environ.get("AGENT_NOTIFY_LOCAL_COMMAND")
            or HOST_RECEIVER_COMMAND
        )
        send_local(payload, command)
        return
    raise SystemExit(f"unsupported transport: {transport}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", default=os.environ.get("AGENT_NOTIFY_AGENT", "auto"))
    parser.add_argument("--target")
    parser.add_argument("--user")
    parser.add_argument("--port", type=int)
    parser.add_argument("--host")
    parser.add_argument("--phone")
    parser.add_argument("--transport", choices=["ssh", "local"])
    parser.add_argument("--local-command")
    parser.add_argument("--config")
    parser.add_argument("--runtime-config")
    parser.add_argument("--remote-command")
    parser.add_argument("--known-hosts")
    parser.add_argument("--strict-host-key-checking")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("event_json", nargs="?")
    args = parser.parse_args()

    config = merge_runtime_config(load_config(args.config), load_runtime_config(args.runtime_config))
    host_config = resolve_host(config, args.host or args.phone)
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
        send_with_retries(payload, args, host_config)
    except (OSError, subprocess.CalledProcessError, socket.timeout) as exc:
        print(f"agent notify failed: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
