# Agent Alert

Agent Alert moves events from a server-side coding agent to a host-side
notification surface.

```text
agent hook -> agent adapter -> normalized notification -> transport -> host receiver
```

## Supported Adapters

- `claude`: Claude Code `Notification` and `Stop` hooks.
- `codex`: Codex `notify` payloads.
- `coco`: initial Coco-compatible adapter for common JSON fields.
- `generic`: fallback adapter.

Add a new agent by adding an adapter class in `agent_hook_notify.py` that
returns the normalized notification JSON.

## Supported Receivers

- `termux`: uses `termux-notification`.
- `macos`: uses `terminal-notifier` when available and falls back to
  `osascript display notification`.

Add a new host by adding a renderer in `agent-host-notify`.

## Termux Host Setup

Install Termux:API app, then in Termux:

```sh
pkg install termux-api openssh python
sshd
mkdir -p ~/.agent-notify/bin
cp agent-host-notify ~/.agent-notify/bin/agent-host-notify
cp agent-ssh ~/.agent-notify/bin/agent-ssh
cp assh-termux ~/.agent-notify/bin/assh
cp agent-takeover-notify ~/.agent-notify/bin/agent-takeover-notify
cp open-termux ~/.agent-notify/bin/open-termux
chmod +x ~/.agent-notify/bin/*
```

Termux settings used by the Open button and normal volume keys:

```properties
allow-external-apps = true
volume-keys = volume
```

Then reload settings:

```sh
termux-reload-settings
```

Connect from the phone:

```sh
~/.agent-notify/bin/assh server
```

## macOS Host Setup

On macOS:

```sh
mkdir -p ~/.agent-notify/bin
cp agent-host-notify ~/.agent-notify/bin/agent-host-notify
cp agent-ssh ~/.agent-notify/bin/agent-ssh
cp assh-macos ~/.agent-notify/bin/assh
cp agent-takeover-notify ~/.agent-notify/bin/agent-takeover-notify
cp open-iterm-hotkey ~/.agent-notify/bin/open-iterm-hotkey
chmod +x ~/.agent-notify/bin/*
```

For richer notifications:

```sh
brew install terminal-notifier
```

Connect from macOS:

```sh
~/.agent-notify/bin/assh server
```

When multiple hosts may log in to the same server at the same time, use an
auto-generated server-side tunnel port:

```sh
~/.agent-notify/bin/agent-ssh --host macbook --receiver macos --local-user macuser --remote-port auto --local-port 22 user@server
```

The generated port is injected into the remote process as
`AGENT_NOTIFY_HOST_PORT`, so hooks launched from that SSH session call back to
the right host. `ExitOnForwardFailure=yes` is enabled, so SSH exits if the
chosen reverse tunnel cannot be opened.

By default, `agent-ssh` also registers the current host into:

```text
~/.agent-notify/runtime.json
```

Hooks read `runtime.json` before environment variables and static config, so a
new login can take over notifications from an already-running tmux/agent
session. Use `--no-register` to disable this behavior.

Manual takeover from any injected SSH shell:

```sh
~/.agent-notify/bin/agent-takeover-notify
```

The wrapper injects these remote environment variables:

```sh
AGENT_NOTIFY_HOST
AGENT_NOTIFY_HOST_USER
AGENT_NOTIFY_HOST_TARGET
AGENT_NOTIFY_HOST_PORT
AGENT_NOTIFY_TRANSPORT
AGENT_NOTIFY_KNOWN_HOSTS
AGENT_NOTIFY_STRICT_HOST_KEY_CHECKING
AGENT_NOTIFY_REMOTE_COMMAND
```

## Server Config

Install the server-side hook entry and takeover helper on the agent server:

```sh
mkdir -p ~/.agent-notify/bin
cp agent_hook_notify.py ~/.agent-notify/bin/agent-hook-notify
cp agent-takeover-notify ~/.agent-notify/bin/agent-takeover-notify
chmod +x ~/.agent-notify/bin/agent-hook-notify ~/.agent-notify/bin/agent-takeover-notify
```

```sh
mkdir -p ~/.agent-notify
cp config.example.json ~/.agent-notify/config.json
```

Pick a host:

```sh
export AGENT_NOTIFY_HOST=phone
```

Or pass it per command:

```sh
./agent_hook_notify.py --agent claude --host phone
./agent_hook_notify.py --agent codex --host macbook '{"type":"agent-turn-complete","last-assistant-message":"Done"}'
```

## Claude Code

Use this command in Claude Code `Notification` and `Stop` hooks:

```sh
~/.agent-notify/bin/agent-hook-notify --agent claude
```

## Codex

Use this in `~/.codex/config.toml`:

```toml
notify = ["/home/you/.agent-notify/bin/agent-hook-notify", "--agent", "codex"]
```

## Notification Payload

Receivers consume this normalized JSON:

```json
{
  "title": "Codex · app",
  "content": "Task finished",
  "id": "codex-app",
  "agent": "codex",
  "event": "agent-turn-complete",
  "priority": "max",
  "group": "agent",
  "channel": "agent-alerts-v2",
  "sound": true,
  "vibrate": "500,300,500",
  "button1": "Open",
  "button1_action": "~/.agent-notify/bin/open-termux"
}
```
