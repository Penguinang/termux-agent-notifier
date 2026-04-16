# Agent Notify

Server-side hook -> SSH reverse tunnel -> Termux notification.

## Phone setup

Install Termux:API app, then in Termux:

```sh
pkg install termux-api openssh python
sshd
mkdir -p ~/.agent-alert/bin
cp agent-phone-notify ~/.agent-alert/bin/agent-phone-notify
cp open-termux ~/.agent-alert/bin/open-termux
chmod +x ~/.agent-alert/bin/agent-phone-notify ~/.agent-alert/bin/open-termux
```

## SSH tunnel

From the phone, connect to the agent server with a reverse tunnel:

```sh
ssh -R 18022:127.0.0.1:8022 user@server
```

## Server test

```sh
echo '{"hook_event_name":"Notification","message":"Claude needs approval","cwd":"/repo/app"}' \
  | ./agent_hook_notify.py --agent claude --user termux_user --target 127.0.0.1 --port 18022
```

Or set defaults on the server:

```sh
export AGENT_NOTIFY_PHONE_USER=termux_user
export AGENT_NOTIFY_PHONE_TARGET=127.0.0.1
export AGENT_NOTIFY_PHONE_PORT=18022
export AGENT_NOTIFY_KNOWN_HOSTS=/tmp/agent-notify-known-hosts
export AGENT_NOTIFY_STRICT_HOST_KEY_CHECKING=accept-new
```

## Multiple phones

Use a config file so hooks do not hard-code phone usernames or ports:

```sh
mkdir -p ~/.config/agent-notify
cp config.example.json ~/.config/agent-notify/config.json
```

Then pick a phone by profile:

```sh
echo '{"hook_event_name":"Notification","message":"Claude needs approval","cwd":"/repo/app"}' \
  | ./agent_hook_notify.py --agent claude --phone pixel
```

You can also set:

```sh
export AGENT_NOTIFY_PHONE=pixel
```

## Claude Code config

Put the content of `claude-settings.example.json` into `~/.claude/settings.json`
or `.claude/settings.local.json`, and replace `/absolute/path/to/...`.

## Notification fields

The phone receiver supports these JSON fields:

```json
{
  "title": "Claude · app",
  "content": "Needs approval",
  "id": "claude-app",
  "priority": "high",
  "icon": "smart_toy",
  "group": "agent",
  "sound": true,
  "vibrate": "100,100,100",
  "ongoing": false,
  "alert_once": true,
  "button1": "Open",
  "button1_action": "termux-toast 'Open action'",
  "image_path": "/data/data/com.termux/files/home/pic.png"
}
```
