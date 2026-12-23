#!/usr/bin/env bash
# Orca smoke test in a session of its own: private message bus, home and runtime folders, and a
# headless display. Your desktop, settings and sound are not used. Speech text goes to a log only.
#   BASE_URL=http://127.0.0.1:8000 scripts/screen_reader/run.sh OUTPUT_FOLDER
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
box="$(mktemp -d /tmp/pp-orca.XXXXXX)"
mkdir -p "$box/home/.local/share/orca" "$box/run"
chmod 700 "$box/run"
cp "$here/orca-customizations.py" "$box/home/.local/share/orca/"
# An empty stand-in for the system bus, so nothing here can reach login, power or audio services.
cat > "$box/bus.conf" <<XML
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path=$box/run/system</listen><auth>EXTERNAL</auth>
<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>
XML
dbus-daemon --config-file="$box/bus.conf" --nofork & bus=$!
trap 'kill $bus' EXIT
echo "Private session files: $box"
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 HOME="$box/home" XDG_RUNTIME_DIR="$box/run" \
  GSETTINGS_BACKEND=memory DBUS_SYSTEM_BUS_ADDRESS="unix:path=$box/run/system" PULSE_SERVER=/nonexistent GTK_A11Y=atspi ACCESSIBILITY_ENABLED=1 \
  OUT="$out" PLAN="${PLAN:-audit}" BASE_URL="${BASE_URL:-http://127.0.0.1:8000}" \
  timeout 110 dbus-run-session -- /usr/bin/python3 "$here/session.py"
