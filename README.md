# Agent Alert

Agent Alert 用于把服务器端编码 Agent 的事件转发到主机侧通知界面。

Agent Alert forwards events from a server-side coding agent to a host-side
notification surface.

```text
agent hook -> agent adapter -> normalized notification -> transport -> host receiver
```

## 支持的适配器 / Supported Adapters

- `claude`: Claude Code 的 `Notification` 和 `Stop` hooks。
  `claude`: Claude Code `Notification` and `Stop` hooks.
- `codex`: Codex 的 `notify` payload。
  `codex`: Codex `notify` payloads.
- `coco`: 初始的 Coco 兼容适配器，支持常见 JSON 字段。
  `coco`: initial Coco-compatible adapter for common JSON fields.
- `generic`: 兜底适配器。
  `generic`: fallback adapter.

如需新增 Agent，请在 `agent_hook_notify.py` 中添加一个 adapter class，并返回标准化后的 notification JSON。

To add a new agent, add an adapter class in `agent_hook_notify.py` that returns
the normalized notification JSON.

## 支持的接收端 / Supported Receivers

- `termux`: 使用 `termux-notification`。
  `termux`: uses `termux-notification`.
- `macos`: 优先使用 `terminal-notifier`，不可用时回退到 `osascript display notification`。
  `macos`: uses `terminal-notifier` when available and falls back to
  `osascript display notification`.

如需新增主机，请在 `agent-host-notify` 中添加 renderer。

To add a new host, add a renderer in `agent-host-notify`.

## Termux 主机设置 / Termux Host Setup

先安装 Termux:API app，然后在 Termux 中运行：

Install the Termux:API app first, then run this in Termux:

```sh
./install-client.sh --platform termux
```

安装脚本会把客户端命令复制到 `~/.agent-notify/bin`。如果系统中有 `pkg`，它也会安装 Termux 依赖，并写入这些 Termux 设置：`allow-external-apps = true` 和 `volume-keys = volume`。

The installer copies client commands into `~/.agent-notify/bin`. When `pkg` is
available, it also installs Termux dependencies and writes these Termux
settings: `allow-external-apps = true` and `volume-keys = volume`.

脚本还会写入 `~/.agent-notify/client.env`，`assh` 启动时会读取它。它会创建两个 Termux:Widget dynamic shortcuts：`assh-connect` 和 `assh-tmux`。

It also writes `~/.agent-notify/client.env`, which `assh` reads at startup. It
creates two Termux:Widget dynamic shortcuts: `assh-connect` and `assh-tmux`.

打开 Termux:Widget，点击 `CREATE SHORTCUTS`，即可添加 1x1 launcher shortcuts。

Open Termux:Widget and tap `CREATE SHORTCUTS` to add 1x1 launcher shortcuts.

从手机连接服务器：

Connect from the phone:

```sh
assh server
```

## macOS 主机设置 / macOS Host Setup

在 macOS 上运行：

On macOS:

```sh
./install-client.sh --platform macos
```

如需更丰富的通知效果：

For richer notifications:

```sh
./install-client.sh --platform macos --with-deps
```

安装脚本会写入 `~/.agent-notify/client.env`，`assh` 启动时会读取它。

The installer writes `~/.agent-notify/client.env`, which `assh` reads at
startup.

从 macOS 连接服务器：

Connect from macOS:

```sh
assh server
```

使用自定义的服务器侧主机名或本地 SSH 端口：

Use a custom server-side host name or local SSH port:

```sh
./install-client.sh --platform termux --host-name phone --local-port 8022
./install-client.sh --platform macos --host-name laptop --local-port 22
```

当多个主机可能同时登录同一台服务器时，请使用自动生成的服务器侧反向隧道端口：

When multiple hosts may log in to the same server at the same time, use an
auto-generated server-side reverse tunnel port:

```sh
~/.agent-notify/bin/agent-ssh --host laptop --receiver macos --local-user macuser --remote-port auto --local-port 22 user@server
```

生成的端口会注入远程进程的 `AGENT_NOTIFY_HOST_PORT` 中，因此从该 SSH 会话启动的 hooks 会回调到正确的主机。脚本启用了 `ExitOnForwardFailure=yes`，所以如果所选反向隧道无法打开，SSH 会直接退出。

The generated port is injected into the remote process as
`AGENT_NOTIFY_HOST_PORT`, so hooks launched from that SSH session call back to
the right host. `ExitOnForwardFailure=yes` is enabled, so SSH exits if the
chosen reverse tunnel cannot be opened.

默认情况下，`agent-ssh` 还会把当前主机注册到：

By default, `agent-ssh` also registers the current host into:

```text
~/.agent-notify/runtime.json
```

Hooks 会优先读取 `runtime.json`，然后才读取环境变量和静态配置。这样新的登录会话可以接管已经在运行的 tmux/agent session 的通知。使用 `--no-register` 可禁用该行为。

Hooks read `runtime.json` before environment variables and static config, so a
new login can take over notifications from an already-running tmux/agent
session. Use `--no-register` to disable this behavior.

在任意已注入环境变量的 SSH shell 中手动接管通知：

Manual takeover from any injected SSH shell:

```sh
~/.agent-notify/bin/agent-takeover-notify
```

Wrapper 会注入这些远程环境变量：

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

## 服务器配置 / Server Config

在 Agent 服务器上安装 server-side hook 入口和 takeover helper：

Install the server-side hook entry and takeover helper on the agent server:

```sh
mkdir -p ~/.agent-notify/bin
cp agent_hook_notify.py ~/.agent-notify/bin/agent-hook-notify
cp agent-takeover-notify ~/.agent-notify/bin/agent-takeover-notify
chmod +x ~/.agent-notify/bin/agent-hook-notify ~/.agent-notify/bin/agent-takeover-notify
```

复制示例配置：

Copy the example config:

```sh
mkdir -p ~/.agent-notify
cp config.example.json ~/.agent-notify/config.json
```

选择一个主机：

Pick a host:

```sh
export AGENT_NOTIFY_HOST=phone
```

也可以在每次命令中显式指定：

Or pass it per command:

```sh
./agent_hook_notify.py --agent claude --host phone
./agent_hook_notify.py --agent codex --host laptop '{"type":"agent-turn-complete","last-assistant-message":"Done"}'
```

## Claude Code

在 Claude Code 的 `Notification` 和 `Stop` hooks 中使用这个命令：

Use this command in Claude Code `Notification` and `Stop` hooks:

```sh
~/.agent-notify/bin/agent-hook-notify --agent claude
```

## Codex

在 `~/.codex/config.toml` 中使用：

Use this in `~/.codex/config.toml`:

```toml
notify = ["/home/you/.agent-notify/bin/agent-hook-notify", "--agent", "codex"]
```

## 通知 Payload / Notification Payload

接收端消费以下标准化 JSON：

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
