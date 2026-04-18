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
./install-client.sh --platform termux
```

The installer copies client commands into `~/.agent-notify/bin`, installs
Termux packages when `pkg` is available, and writes these Termux settings:
`allow-external-apps = true` and `volume-keys = volume`.
It also writes `~/.agent-notify/client.env`, which `assh` reads at startup.
It creates three Termux:Widget dynamic shortcuts:
`assh-connect`, `assh-tmux`, and `assh-takeover`.

Open Termux:Widget and tap `CREATE SHORTCUTS` to add 1x1 launcher shortcuts.

Connect from the phone:

```sh
assh server
```

## macOS Host Setup

On macOS:

```sh
./install-client.sh --platform macos
```

For richer notifications:

```sh
./install-client.sh --platform macos --with-deps
```

The installer writes `~/.agent-notify/client.env`, which `assh` reads at
startup.

Connect from macOS:

```sh
assh server
```

Use a custom server-side host name or local SSH port:

```sh
./install-client.sh --platform termux --host-name pixel7 --local-port 8022
./install-client.sh --platform macos --host-name work-mac --local-port 22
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
