#!/usr/bin/env bash
# ForkDiff real Virtax proof, single Actions job:
# install virtax single-node on this runner (SSH to localhost), warm a cart
# machine, capture a Point, fork v1/v1/v2 branches, replay trace, compare.
# Artifacts in proof/ (no keys: operator key is masked, never copied there).
set -euo pipefail
mkdir -p proof
exec > >(tee -a proof/proof.log) 2>&1
echo "== host gate =="; uname -r; ls -l /dev/kvm; nproc; free -h; df -h /
python3 -m forkdiff host-check | tee proof/host-check.json

ROUTE=$(ip route get 1.1.1.1)
CARD=$(echo "$ROUTE" | sed -n 's/.* dev \([^ ]*\).*/\1/p')
IP=$(echo "$ROUTE" | sed -n 's/.* src \([^ ]*\).*/\1/p')
echo "card=$CARD ip=$IP"; ip -br -4 addr
sudo sysctl -w net.ipv4.ip_forward=1 || true
sudo iptables -P FORWARD ACCEPT || true

echo "== ssh to localhost =="
if [ ! -x /usr/sbin/sshd ]; then
  sudo apt-get update -qq && sudo apt-get install -y -qq openssh-server
fi
sudo mkdir -p /run/sshd
sudo ssh-keygen -A >/dev/null
mkdir -p ~/.ssh && chmod 700 ~/.ssh
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N '' -f ~/.ssh/id_ed25519 -q
cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys; chmod 600 ~/.ssh/authorized_keys
sudo /usr/sbin/sshd -p 2222 -o PasswordAuthentication=no -o PidFile=/tmp/sshd.pid || true
cat >> ~/.ssh/config <<EOF
Host virtaxhost
  HostName 127.0.0.1
  Port 2222
  User $(whoami)
  IdentityFile ~/.ssh/id_ed25519
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
EOF
ssh virtaxhost 'sudo -n true && echo SSH_SUDO_OK'

echo "== download virtax-install (checksum verified) =="
curl -fsSLO https://storage.googleapis.com/virtax-releases/latest/virtax-install-linux-x86_64
curl -fsSLO https://storage.googleapis.com/virtax-releases/latest/SHA256SUMS
grep ' virtax-install-linux-x86_64$' SHA256SUMS | sha256sum -c -
chmod +x virtax-install-linux-x86_64 && mv virtax-install-linux-x86_64 virtax-install
./virtax-install --help | head -5 || true

echo "== cluster.toml single-node =="
./virtax-install init --example single-node
python3 - "$IP" "$CARD" <<'PY'
import re, sys
ip, card = sys.argv[1], sys.argv[2]
s = open('cluster.toml').read()
s = re.sub(r'(?m)^ssh\s*=.*$', 'ssh = "virtaxhost"', s)
s = re.sub(r'(?m)^at\s*=.*$', f'at = "{ip}"', s)
s = re.sub(r'blocks\s*=\s*\[[^\]]*\]', f'blocks = ["{ip}/32"]', s)
s = re.sub(r'addresses\s*=\s*\[[^\]]*\]', f'addresses = ["{ip}"]', s)
s = re.sub(r'(?m)^outside\s*=.*$', f'outside = "{card}"', s)
s = re.sub(r'size\s*=\s*"[^"]*"', 'size = "48GiB"', s)
open('cluster.toml', 'w').write(s)
PY
cat cluster.toml | tee proof/cluster.toml
./virtax-install up cluster.toml --dry-run

echo "== virtax-install up =="
timeout 1500 ./virtax-install up cluster.toml

echo "== vx connect =="
curl -fsSL https://storage.googleapis.com/virtax-releases/install-vx.sh | sh
export PATH="$HOME/.local/bin:$PATH"
export VIRTAX_API="$IP"
VIRTAX_API_KEY="$(cat .virtax-state/api-key)"; export VIRTAX_API_KEY
echo "::add-mask::$VIRTAX_API_KEY"
vx node list | tee proof/nodes.txt

jqid() { jq -r .id; }
echo "== network + disk + source machine =="
NET=$(vx network create --name forkdiff --json | tee proof/network.json | jqid)
BOOT=$(vx disk from-image docker.io/library/python:3.12-slim --name forkdiff-boot --json | tee proof/boot-disk.json | jqid)
vx disk wait "$BOOT"
SRC=$(vx machine create "$BOOT" --name forkdiff-src --cpus 2 --memory 2G \
  --net "eth0=$NET" --json -- sleep infinity | tee proof/src-machine.json | jqid)
vx machine wait "$SRC" running
vx machine fs write "$SRC" /cart.py < forkdiff/cart.py
vx machine exec "$SRC" -- sh -c 'setsid nohup env CART_VERSION=v1 PORT=8080 python3 /cart.py >/tmp/cart.log 2>&1 </dev/null & sleep 2; cat /tmp/cart.log'

alloc_port() { # machine name -> prints address:port
  local m=$1 name=$2 p
  p=$(vx port allocate ports tcp --to "$m:eth0:8080" --name "$name" --json | tee "proof/port-$name.json" | jqid)
  vx port get "$p" --json | tee "proof/port-$name-get.json" >/dev/null
  a=$(jq -r '"\(.address):\(.port)"' "proof/port-$name-get.json"); g=$(vx machine get "$m" --json | tee "proof/$name-machine-get.json" | jq -r '[..|strings|select(test("^10[.]64[.][0-9]+[.][0-9]+$"))][0]//empty'); echo "candidates public=$a ingress=10.255.255.250:${a##*:} guest=$g:8080" >&2; vx machine exec "$m" -- python3 -c 'import urllib.request;print(urllib.request.urlopen("http://127.0.0.1:8080/healthz",timeout=3).read().decode())' >&2 || true; for i in $(seq 1 30); do for c in "$a" "10.255.255.250:${a##*:}" "127.0.0.1:${a##*:}" "$g:8080"; do curl -fsS --max-time 2 "http://$c/healthz" >/dev/null 2>&1 && { echo "reachable $c" >&2; echo "$c"; return 0; }; done; sleep 2; done; echo "no ingress candidate answered for $a" >&2; ss -tln >&2 || true; echo "$a"
}
SRC_ADDR=$(alloc_port "$SRC" src)
echo "src at $SRC_ADDR"
for i in $(seq 1 30); do curl -fsS "http://$SRC_ADDR/healthz" && break || sleep 2; done | tee proof/src-healthz.json; echo
curl -fsS -X POST "http://$SRC_ADDR/__warm" -H 'Content-Type: application/json' \
  -d '{"marker":"forkdiff-warm-2026"}' | tee proof/src-warm.json; echo

echo "== capture Point =="
PNT=$(vx machine capture "$SRC" --name forkdiff-warm --json | tee proof/point.json | jqid)
vx point wait "$PNT"
vx point get "$PNT" --json | tee proof/point-get.json
POINT_BOOT=$(jq -r '.disks[] | select(.name=="boot") | .disk' proof/point-get.json)
echo "point=$PNT point_boot_disk=$POINT_BOOT"

branch() { # name version outfile
  local name=$1 version=$2 out=$3 disk m addr
  disk=$(vx disk copy "$POINT_BOOT" --name "$name-boot" --json | tee "proof/$name-disk.json" | jqid)
  m=$(vx machine create "$disk" --point "$PNT" --name "$name" \
    --net "eth0=$NET" --json | tee "proof/$name-machine.json" | jqid)
  vx machine wait "$m" running
  addr=$(alloc_port "$m" "$name")
  echo "$name machine=$m addr=$addr version=$version"
  for i in $(seq 1 30); do curl -fsS "http://$addr/healthz" && break || sleep 2; done \
    | tee "proof/$name-healthz.json"; echo
  grep -q '"warmed": true' "proof/$name-healthz.json" || { echo "FAIL $name not warmed (memory fork lost)"; return 1; }
  curl -fsS -X POST "http://$addr/__version" -H 'Content-Type: application/json' \
    -d "{\"version\":\"$version\"}" | tee "proof/$name-version.json"; echo
  python3 -m forkdiff replay "http://$addr" --out "$out"
  echo "$m" > "proof/$name-machine-id.txt"
}

echo "== branches from same Point =="
branch forkdiff-v1a v1 proof/v1a.json
branch forkdiff-v1b v1 proof/v1b.json
branch forkdiff-v2 v2 proof/v2.json

echo "== branch isolation marker =="
vx machine exec "$(cat proof/forkdiff-v1a-machine-id.txt)" -- sh -c 'echo only-in-v1a > /tmp/marker.txt; cat /tmp/marker.txt'
if vx machine exec "$(cat proof/forkdiff-v1b-machine-id.txt)" -- test -f /tmp/marker.txt; then
  echo "FAIL marker leaked into v1b"; exit 1
else echo "isolation OK: marker absent in v1b"; fi | tee proof/isolation.txt

echo "== compare =="
python3 -m forkdiff compare proof/v1a.json proof/v1b.json > proof/diff-v1-v1.json; echo "v1/v1 identical OK"
python3 -m forkdiff compare proof/v1a.json proof/v2.json > proof/diff-v1-v2.json || true
cat proof/diff-v1-v2.json
python3 - <<'PY'
import json
d11 = json.load(open('proof/diff-v1-v1.json'))
d12 = json.load(open('proof/diff-v1-v2.json'))
assert d11['identical'] and d11['diff_count'] == 0, d11
assert not d12['identical'] and d12['seeded_diff_isolated'], d12
assert d12['first_divergence_name'] == 'apply_save10', d12
summary = {
  "proof": "REAL VIRTAX RUN (GitHub Actions single-node cluster)",
  "point_id": json.load(open('proof/point-get.json'))['id'],
  "v1_v1_diff_count": d11['diff_count'],
  "v1_v2_diff_count": d12['diff_count'],
  "first_divergence": d12['first_divergence_name'],
  "seeded_diff_isolated": d12['seeded_diff_isolated'],
}
json.dump(summary, open('proof/summary.json', 'w'), indent=2)
print(json.dumps(summary, indent=2))
PY
echo "FORKDIFF VIRTAX PROOF PASS"
