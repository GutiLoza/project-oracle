#!/bin/bash
set -euo pipefail
export LC_ALL=C
umask 077

if (( $# < 2 || $# > 3 )); then
  printf 'Usage: bash %s <verified-gguf> <new-results-directory> [baseline|thread-sweep|compare-2b|compare-smollm3]\n' "$0" >&2
  exit 2
fi

profile=${3:-baseline}
model_sha=217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14
script_dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
candidate_model=
persona_args=()
case "$profile" in
  baseline|compare-2b|compare-smollm3)
    prompt_tokens=128,256,512
    generation_tokens=32,64,128
    thread_counts=4
    limit=8m
    ;;
  thread-sweep)
    prompt_tokens=128
    generation_tokens=64
    thread_counts=1,2,3,4
    limit=12m
    ;;
  *)
    printf 'Unknown benchmark profile %s\n' "$profile" >&2
    exit 2
    ;;
esac
case "$profile" in
  compare-2b)
    model_sha=aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223
    candidate_model=Qwen3.5-2B-Q4_K_M.gguf
    candidate_template=7f0e529032c25183bcd66c7f238da2d377f43be754a94e2725a58c4e16d2ed67
    candidate_dataset="$script_dir/oracle-spanish-pilot-v1.json"
    ;;
  compare-smollm3)
    model_sha=8334b850b7bd46238c16b0c550df2138f0889bf433809008cc17a8b05761863e
    candidate_model=SmolLM3-Q4_K_M.gguf
    candidate_template=b9b66f04c64fbb8695cf5b35c37780efd0b8e0829fbfe3e30fafb9f469b7d30e
    candidate_dataset="$script_dir/oracle-bench-v1-screening.json"
    persona_file="$script_dir/oracle-persona-casual-v2.txt"
    test -r "$persona_file"
    persona_args=(--system-prompt "$persona_file")
    ;;
esac

model=$(realpath -e -- "$1")
audit=$2
bench=/opt/oracle/llama.cpp/v1.1.0-1715275/bin/llama-bench
service=oracle-inference.service
if [[ -n "$candidate_model" ]]; then
  test -r "$script_dir/compare_spanish_pilot.py"
  test -r "$candidate_dataset"
fi
mkdir -- "$audit"
exec > >(trap '' HUP; tee -p -i "$audit/maintenance.log") 2>&1

bench_job=
vmstat_job=
sampler_job=
restore_required=0

stop_job() {
  local pid=$1
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || :
    wait "$pid" 2>/dev/null || :
  fi
}

restore_service() {
  if pgrep -x llama-bench > /dev/null || pgrep -u "$(id -u)" -x llama-server > /dev/null; then
    printf 'The temporary benchmark or candidate process is still running.\n' >&2
    return 1
  fi
  sudo -n systemctl start "$service" || sudo systemctl start "$service" || return
  systemctl is-active "$service" || return
  systemctl is-enabled "$service" || return
  python3 -B - <<'PYTHON_HEALTH' || return
import http.client
import json
import subprocess
import time

deadline = time.monotonic() + 45
while time.monotonic() < deadline:
    connection = http.client.HTTPConnection("127.0.0.1", 8080, timeout=2)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        if response.status == 200 and json.load(response).get("status") == "ok":
            output = subprocess.check_output(
                ["ss", "-H", "-ltn", "sport = :8080"], text=True
            )
            if [line.split()[3] for line in output.splitlines()] != ["127.0.0.1:8080"]:
                raise RuntimeError("Unexpected listener after service restore")
            print("Oracle loopback health check passed")
            break
    except (OSError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    time.sleep(0.5)
else:
    raise TimeoutError("Oracle was not healthy after the service start")
PYTHON_HEALTH
  restore_required=0
  printf 'Oracle service restored '
  date -Is
}

cleanup() {
  local result=$?
  trap - EXIT
  printf 'benchmark_workflow_status=%s\n' "$result" > "$audit/exit-status.txt"
  stop_job "$bench_job"
  stop_job "$vmstat_job"
  stop_job "$sampler_job"
  if (( restore_required )); then
    if ! restore_service; then
      printf 'Service restore needs attention. Check systemctl status %s.\n' "$service" >&2
      result=1
    fi
  fi
  printf 'final_status=%s\n' "$result" >> "$audit/exit-status.txt"
  exit "$result"
}

trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

systemctl is-active "$service"
systemctl is-enabled "$service"
printf '%s  %s\n' \
  bd812921da7fd74b3351e2ded89d8b0bd0e1fa08f09bd1fa839f450ea05d0b6f "$bench" \
  "$model_sha" "$model" \
  | sha256sum --check
printf '[Guest before]\n'
free -m
awk '/^pswp(in|out) /' /proc/vmstat
sudo -v

restore_required=1
sudo -n systemctl stop "$service"
stopped_at=$SECONDS
printf 'Oracle service stopped '
date -Is
test -z "$(ss -H -ltn 'sport = :8080')"
if pgrep -x llama-server > /dev/null; then
  printf 'A llama-server process is still running.\n' >&2
  exit 1
fi

vmstat -y -w -t 2 > "$audit/guest-vmstat.txt" &
vmstat_job=$!
printf 'Running the %s profile, with a %s benchmark limit.\n' "$profile" "$limit"
timeout --signal=TERM --kill-after=10s "$limit" "$bench" -m "$model" \
  -p "$prompt_tokens" -n "$generation_tokens" -r 5 -t "$thread_counts" -ngl 0 -o jsonl \
  > "$audit/llama-bench.jsonl" 2> "$audit/llama-bench.stderr" &
bench_job=$!
(
  printf 'timestamp\trss_kib\tguest_available_kib\tpswpin\tpswpout\n'
  while kill -0 "$bench_job" 2>/dev/null; do
    child=$(pgrep -P "$bench_job" -x llama-bench || :)
    if [[ -n "$child" && -r /proc/$child/status ]]; then
      rss=$(awk '/^VmRSS:/ {print $2}' "/proc/$child/status" 2>/dev/null || :)
      if [[ -n "$rss" ]]; then
        read -r available swap_in swap_out < <(
          awk '/^MemAvailable:/ {m=$2} /^pswpin / {i=$2} /^pswpout / {o=$2}
            END {print m, i, o}' /proc/meminfo /proc/vmstat
        )
        printf '%s\t%s\t%s\t%s\t%s\n' "$(date -Is)" "$rss" "$available" "$swap_in" "$swap_out"
      fi
    fi
    sleep 2
  done
) > "$audit/benchmark-memory.tsv" &
sampler_job=$!

wait "$bench_job"
bench_job=
stop_job "$vmstat_job"
vmstat_job=
stop_job "$sampler_job"
sampler_job=
printf 'Standalone benchmark finished '
date -Is
if [[ -n "$candidate_model" ]]; then
  remaining=$((720 - (SECONDS - stopped_at)))
  if (( remaining <= 0 )); then
    printf 'The 12-minute candidate testing window has elapsed.\n' >&2
    exit 1
  fi
  printf 'Starting temporary loopback quality and streaming checks for %s.\n' "$candidate_model"
  timeout --signal=TERM --kill-after=10s "${remaining}s" python3 -B "$script_dir/compare_spanish_pilot.py" \
    --dataset "$candidate_dataset" --output "$audit/candidate-http" \
    --model-name "$candidate_model" --template-sha256 "$candidate_template" \
    "${persona_args[@]}" \
    --server /opt/oracle/llama.cpp/v1.1.0-1715275/bin/llama-server --model "$model" &
  bench_job=$!
  wait "$bench_job"
  bench_job=
fi
restore_service

python3 -B - "$audit/llama-bench.jsonl" "$prompt_tokens" "$generation_tokens" "$thread_counts" <<'PYTHON_BENCH_VERIFY'
import json
from pathlib import Path
import sys

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
prompts, generations, thread_counts = [list(map(int, sizes.split(","))) for sizes in sys.argv[2:]]
workloads = [(size, 0) for size in prompts] + [(0, size) for size in generations]
expected = {(threads, prompt, generation) for threads in thread_counts for prompt, generation in workloads}
actual = {(row["n_threads"], row["n_prompt"], row["n_gen"]) for row in rows}
if len(rows) != len(expected) or actual != expected:
    raise RuntimeError(f"Unexpected benchmark workload rows: {actual}")
for row in rows:
    if row["n_gpu_layers"] != 0:
        raise RuntimeError("Unexpected GPU configuration")
    if len(row["samples_ns"]) != 5 or len(row["samples_ts"]) != 5:
        raise RuntimeError("Expected five samples per workload")
print(f"Verified {len(rows)} workload rows and {5 * len(rows)} raw samples")
PYTHON_BENCH_VERIFY
printf '[Guest after]\n'
free -m
awk '/^pswp(in|out) /' /proc/vmstat
printf 'Oracle standalone benchmark complete.\n'
