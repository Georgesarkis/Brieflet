#!/bin/bash
# Self-hosted GitHub Actions runner for the Brieflet PR bot, as your normal user (never root).
# Outbound connection to GitHub only: no open port, no webhook.
#
#   bash examples/install-runner.sh <owner/repo> <registration-token>
#     token: the repo → Settings → Actions → Runners → New self-hosted runner → Linux x64 (the --token value, valid 1 h)
#
# Then, once, from the runner folder:  sudo ./svc.sh install "$USER"  →  sudo ./svc.sh start
set -euo pipefail
REPO="${1:?usage: install-runner.sh <owner/repo> <registration-token>}"
TOKEN="${2:?usage: install-runner.sh <owner/repo> <registration-token>}"
DIR="$HOME/actions-runner-${REPO//\//-}"
[ "$(id -u)" -ne 0 ] || { echo "run as your user, not root"; exit 2; }
python3 -c 'import venv, ensurepip' 2>/dev/null || { echo "need python3-venv (sudo apt install python3-venv)"; exit 2; }
mkdir -p "$DIR" && cd "$DIR"
if [ ! -x ./config.sh ]; then
  TAG="$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest | python3 -c 'import sys,json;print(json.load(sys.stdin)["tag_name"])')"
  F="actions-runner-linux-x64-${TAG#v}.tar.gz"
  curl -fsSLO "https://github.com/actions/runner/releases/download/$TAG/$F"
  # expected SHA-256: GitHub's asset digest, else the linux-x64 marker in the release notes
  WANT="$(curl -fsSL "https://api.github.com/repos/actions/runner/releases/tags/$TAG" | python3 -c "
import sys, json, re
r = json.load(sys.stdin)
d = [a.get('digest') or '' for a in r['assets'] if a['name'] == '$F']
if d and d[0].startswith('sha256:'):
    print(d[0][7:])
else:
    m = re.search(r'BEGIN SHA linux-x64\s*-->\s*([0-9a-f]{64})', r.get('body') or '')
    print(m.group(1) if m else '')")"
  GOT="$(sha256sum "$F" | cut -d' ' -f1)"
  if [ -z "$WANT" ] || [ "$WANT" != "$GOT" ]; then echo "SHA-256 mismatch ($GOT vs '$WANT'), stopping"; rm -f "$F"; exit 1; fi
  tar xzf "$F" && rm -f "$F"
fi
./config.sh --unattended --replace --url "https://github.com/$REPO" --token "$TOKEN" \
  --name "$(hostname)-brieflet" --labels self-hosted,brieflet --work _work
echo "Registered. Now, from $DIR:  sudo ./svc.sh install $USER  then  sudo ./svc.sh start"
