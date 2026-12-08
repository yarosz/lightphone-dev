#!/usr/bin/env bash
# Puts storyboards, GIFs and screenshots in front of the person, wherever they are.
#   deliver.sh clients                 the Rex clients connected now: platform, label, Tailscale node
#   deliver.sh where                   those clients whose device answers a Tailscale ping now; one line
#                                      means the person is there, more than one means ask
#   Devices listed in ~/.config/lp3-mock/never (one Tailscale or Rex name per line: an always-on
#   machine nobody reads on) are left out of `where`; send to them only when asked by name.
#   deliver.sh devices                 this tailnet's devices that can take a Taildrop
#   deliver.sh taildrop <device> F...  send files to a Tailscale device (they land in its Files app)
#   deliver.sh open F...               open files on this Mac's own screen
# Rex can't say which client sent the last message; `where` narrows it, see ../SKILL.md, "Deliver".
set -euo pipefail
ts() {
  if command -v tailscale >/dev/null 2>&1; then tailscale "$@"
  else /Applications/Tailscale.app/Contents/MacOS/Tailscale "$@"; fi
}
case "${1:-}" in
  clients)
    rex client list --json | python3 -c '
import json, sys
for c in json.load(sys.stdin)["clients"]:
    i, p = c.get("info", {}), c.get("principal", {})
    if i.get("kind") != "app":
        continue
    print(i.get("platform", "?"), i.get("label", "-"), "via", p.get("node") or "this machine", "since", c.get("connected_at", "?")[:16])'
    ;;
  where)
    rex client list --json | python3 -c '
import json, sys
for c in json.load(sys.stdin)["clients"]:
    i, p = c.get("info", {}), c.get("principal", {})
    if i.get("kind") == "app":
        print(i.get("platform", "?"), i.get("label", "-"), p.get("node") or "-")' |
    while read -r platform label node; do
      if grep -qxF -e "$node" -e "$label" "$HOME/.config/lp3-mock/never" 2>/dev/null; then continue; fi
      if [ "$node" = "-" ]; then echo "$platform $label this-machine"
      elif ts ping -c 1 --timeout 3s "$node" >/dev/null 2>&1; then echo "$platform $label $node"
      fi
    done
    ;;
  devices) ts file cp --targets ;;
  taildrop) shift; dev=$1; shift; ts file cp "$@" "$dev:" && echo "sent ${#} file(s) to $dev" ;;
  open) shift; open "$@" ;;
  *) sed -n 2,7p "$0"; exit 2 ;;
esac
