#!/bin/sh
set -eu

usage() {
  cat <<'EOF'
Usage:
  install-client.sh [options]

Options:
  --platform auto|termux|macos  Host platform, default: auto.
  --prefix DIR                 Install prefix, default: ~/.agent-notify.
  --host-name NAME             Server-side host profile name.
  --server HOST                Default SSH server alias, default: server.
  --local-port PORT            Local sshd port, default: 8022 on Termux, 22 on macOS.
  --remote-port PORT           Server reverse tunnel port, default: auto.
  --no-rc                      Do not add ~/.agent-notify/bin to shell rc.
  --with-deps                  Install optional dependencies when possible.
  --no-deps                    Do not install dependencies.

Examples:
  ./install-client.sh
  ./install-client.sh --platform termux --with-deps
  ./install-client.sh --platform macos
EOF
}

die() {
  echo "install-client: $*" >&2
  exit 1
}

log() {
  echo "install-client: $*" >&2
}

script_dir() {
  dir=$(
    CDPATH= cd "$(dirname "$0")" >/dev/null 2>&1
    pwd
  )
  printf '%s\n' "$dir"
}

detect_platform() {
  if [ -n "${TERMUX_VERSION:-}" ] || [ "${PREFIX:-}" = "/data/data/com.termux/files/usr" ]; then
    echo termux
    return
  fi
  if command -v termux-info >/dev/null 2>&1; then
    echo termux
    return
  fi
  if [ "$(uname -s 2>/dev/null || echo unknown)" = "Darwin" ]; then
    echo macos
    return
  fi
  die "cannot detect platform; pass --platform termux or --platform macos"
}

copy_file() {
  src=$1
  dst=$2
  [ -f "$src" ] || die "missing source file: $src"
  cp "$src" "$dst"
  chmod +x "$dst"
}

install_deps_termux() {
  command -v pkg >/dev/null 2>&1 || return 0
  log "installing Termux packages: termux-api openssh python"
  pkg install -y termux-api openssh python
}

install_deps_macos() {
  if command -v terminal-notifier >/dev/null 2>&1; then
    return 0
  fi
  if command -v brew >/dev/null 2>&1; then
    log "installing terminal-notifier"
    brew install terminal-notifier
    return 0
  fi
  log "brew not found; skipping terminal-notifier"
}

set_termux_property() {
  file=$1
  key=$2
  value=$3
  if [ -f "$file" ] && grep -q "^${key}[[:space:]]*=" "$file"; then
    tmp="${file}.tmp.$$"
    sed "s|^${key}[[:space:]]*=.*|${key} = ${value}|" "$file" >"$tmp"
    mv "$tmp" "$file"
  else
    printf '%s = %s\n' "$key" "$value" >>"$file"
  fi
}

configure_termux() {
  mkdir -p "$HOME/.termux"
  props="$HOME/.termux/termux.properties"
  touch "$props"
  set_termux_property "$props" "allow-external-apps" "true"
  set_termux_property "$props" "volume-keys" "volume"
  if command -v termux-reload-settings >/dev/null 2>&1; then
    termux-reload-settings || true
  fi
}

write_client_env() {
  file="$prefix/client.env"
  tmp="${file}.tmp.$$"
  cat >"$tmp" <<EOF
AGENT_NOTIFY_HOST=$host_name
AGENT_NOTIFY_RECEIVER=$platform
AGENT_NOTIFY_HOST_PORT=$remote_port
AGENT_NOTIFY_LOCAL_SSH_PORT=$local_port
AGENT_NOTIFY_HOST_TARGET=127.0.0.1
AGENT_NOTIFY_SERVER=$server_host
EOF
  mv "$tmp" "$file"
}

write_termux_shortcut() {
  file=$1
  shift
  tmp="${file}.tmp.$$"
  {
    printf '%s\n' '#!/data/data/com.termux/files/usr/bin/sh'
    printf '%s\n' 'set -u'
    printf '%s\n' 'if [ -f "$HOME/.agent-notify/client.env" ]; then'
    printf '%s\n' '  . "$HOME/.agent-notify/client.env"'
    printf '%s\n' 'fi'
    printf '%s\n' 'server="${AGENT_NOTIFY_SERVER:-server}"'
    printf '%s\n' "$@"
  } >"$tmp"
  mv "$tmp" "$file"
  chmod +x "$file"
}

install_termux_shortcuts() {
  shortcuts_dir="$HOME/.termux/widget/dynamic_shortcuts"
  mkdir -p "$shortcuts_dir"

  write_termux_shortcut "$shortcuts_dir/assh-connect" \
    'exec "$HOME/.agent-notify/bin/assh" "$server"'

  write_termux_shortcut "$shortcuts_dir/assh-tmux" \
    'session="${AGENT_NOTIFY_TMUX_SESSION:-agent}"' \
    'if command -v termux-dialog >/dev/null 2>&1; then' \
    '  server_input=$(termux-dialog text -t "ssh server" -i "$server" 2>/dev/null || true)' \
    '  server_picked=$(printf "%s" "$server_input" | sed -n '\''s/.*"text"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'\'')' \
    '  [ -n "$server_picked" ] && server="$server_picked"' \
    '  input=$(termux-dialog text -t "tmux session" -i "$session" 2>/dev/null || true)' \
    '  picked=$(printf "%s" "$input" | sed -n '\''s/.*"text"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'\'')' \
    '  [ -n "$picked" ] && session="$picked"' \
    'fi' \
    'case "$session" in *[!A-Za-z0-9_.-]*|"") session=agent ;; esac' \
    'AGENT_NOTIFY_FORCE_TTY=1 exec "$HOME/.agent-notify/bin/assh" "$server" "tmux new -A -s $session"'

  write_termux_shortcut "$shortcuts_dir/assh-takeover" \
    'AGENT_NOTIFY_FORCE_TTY=1 exec "$HOME/.agent-notify/bin/assh" "$server" "agent-takeover-notify >/dev/null 2>&1; exec \${SHELL:-/bin/sh} -l"'

  log "installed Termux dynamic shortcuts into $shortcuts_dir"
  log "open Termux:Widget and tap CREATE SHORTCUTS"
}

rc_files() {
  shell_name=$(basename "${SHELL:-sh}")
  case "$shell_name" in
    zsh)
      printf '%s\n' "$HOME/.zshrc"
      ;;
    bash)
      printf '%s\n' "$HOME/.bashrc"
      ;;
    *)
      printf '%s\n' "$HOME/.profile"
      ;;
  esac
}

ensure_path_in_rc() {
  rc_file=$(rc_files | head -n 1)
  mkdir -p "$(dirname "$rc_file")"
  touch "$rc_file"
  marker="# agent-notify client path"
  if grep -q "$marker" "$rc_file"; then
    return
  fi
  {
    printf '\n%s\n' "$marker"
    printf 'export PATH="$HOME/.agent-notify/bin:$PATH"\n'
  } >>"$rc_file"
  log "added ~/.agent-notify/bin to $rc_file"
}

platform=auto
prefix="$HOME/.agent-notify"
write_rc=1
deps=auto
host_name=
server_host=server
local_port=
remote_port=auto

while [ "$#" -gt 0 ]; do
  case "$1" in
    --platform)
      platform=$2
      shift 2
      ;;
    --prefix)
      prefix=$2
      shift 2
      ;;
    --host-name)
      host_name=$2
      shift 2
      ;;
    --server)
      server_host=$2
      shift 2
      ;;
    --local-port)
      local_port=$2
      shift 2
      ;;
    --remote-port)
      remote_port=$2
      shift 2
      ;;
    --no-rc)
      write_rc=0
      shift
      ;;
    --with-deps)
      deps=yes
      shift
      ;;
    --no-deps)
      deps=no
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "unknown option: $1"
      ;;
  esac
done

[ "$platform" = auto ] && platform=$(detect_platform)
case "$platform" in
  termux|macos) ;;
  *) die "unsupported platform: $platform" ;;
esac

if [ -z "$host_name" ]; then
  case "$platform" in
    termux) host_name=phone ;;
    macos) host_name=macbook ;;
  esac
fi

if [ -z "$local_port" ]; then
  case "$platform" in
    termux) local_port=8022 ;;
    macos) local_port=22 ;;
  esac
fi

src_dir=$(script_dir)
bin_dir="$prefix/bin"
mkdir -p "$bin_dir"
write_client_env

copy_file "$src_dir/agent-host-notify" "$bin_dir/agent-host-notify"
copy_file "$src_dir/agent-ssh" "$bin_dir/agent-ssh"
copy_file "$src_dir/agent-takeover-notify" "$bin_dir/agent-takeover-notify"

case "$platform" in
  termux)
    if [ "$deps" != no ]; then
      install_deps_termux
    fi
    copy_file "$src_dir/assh-termux" "$bin_dir/assh"
    copy_file "$src_dir/open-termux" "$bin_dir/open-termux"
    configure_termux
    install_termux_shortcuts
    ;;
  macos)
    if [ "$deps" = yes ]; then
      install_deps_macos
    fi
    copy_file "$src_dir/assh-macos" "$bin_dir/assh"
    copy_file "$src_dir/open-iterm-hotkey" "$bin_dir/open-iterm-hotkey"
    ;;
esac

if [ "$write_rc" = 1 ]; then
  ensure_path_in_rc
fi

log "installed client for $platform into $prefix"
log "wrote $prefix/client.env"
log "open a new shell, or run: export PATH=\"\$HOME/.agent-notify/bin:\$PATH\""
log "connect with: assh <server-host>"
