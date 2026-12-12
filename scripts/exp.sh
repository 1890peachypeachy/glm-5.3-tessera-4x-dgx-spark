#!/usr/bin/env bash
# Sequential A/B runner. Each line of $1: <label>|<manifest>|<env assignments>|<extra flags>
cd "$(dirname "$0")"
for n in spark1 spark2 spark3 spark4; do scp -q tess_up.sh $n:/var/tmp/tessera-0.7.0/tess_up.sh; done
BASE='--spec-adaptive --mtp auto --reads direct --read-threads 16'
while IFS='|' read -r label man envs extra base; do
  B="${base:-$BASE}"
  [ -z "$label" ] && continue; case $label in \#*) continue;; esac
  for n in spark1 spark2 spark3 spark4; do ssh $n 'pkill -TERM -f "tessera-0.7.0/tesserax"; for i in $(seq 1 60); do pgrep -f "tessera-0.7.0/tesserax" >/dev/null || exit 0; sleep 1; done; pkill -9 -f "tessera-0.7.0/tesserax"' </dev/null & done; wait
  for r in "spark1 1" "spark2 2" "spark4 3" "spark3 0"; do set -- $r
    ssh $1 "$envs EXTRA='$B $extra' bash /var/tmp/tessera-0.7.0/tess_up.sh $2 $man" </dev/null >/dev/null; done
  sleep 100; ok=
  for i in $(seq 1 60); do curl -sf -m5 http://<HEAD_IP>:8100/v1/models >/dev/null && { ok=1; break; }
    ssh spark3 'pgrep -f "tessera-0.7.0/tesserax" >/dev/null' </dev/null || break; sleep 10; done
  if [ -z "$ok" ]; then ssh spark3 "cat /tmp/tess-rank0.log" </dev/null > "fail-$label.log"; echo "$label FAILED (fail-$label.log)"; continue; fi
  echo "$label mem: $(for n in spark1 spark3; do ssh $n 'grep MemAvailable /proc/meminfo | awk "{printf \"%.1f \", \$2/1048576}"' </dev/null; done)"
  if [ -n "$ACCEPT_ONLY" ]; then python3 -I accept.py <HEAD_IP>:8100 2>&1 | sed "s/^/$label /" | tee "acc-$label.txt"; continue; fi
  python3 -I bench.py http://<HEAD_IP>:8100/v1 "$label" 2>&1 | tee "bench-$label.txt"; for k in 1 2 3; do python3 -I longctx.py http://<HEAD_IP>:8100/v1 100000 "$label" 2>&1 | tail -2 | tee -a "bench-$label.txt"; done
done < "$1"
