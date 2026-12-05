# Batch 3 persistent inference service

Owner approved Batch 3 on December 2, 2026. Deployment passed and the service is active and enabled at boot.

## Purpose and impact

Install the already verified binaries and model on Oracle, create a dedicated system account, and start an IPv4 loopback inference service. Enable it at boot after the service passes health and streaming checks. The unit uses the smoke-tested CPU settings and sets a three-second restart delay with a limit of three starts in 60 seconds. The account has read access to the model and the unit runs with a read-only system filesystem view. [Draft unit](../../configs/systemd/oracle-inference.service) · [systemd service behavior](https://www.freedesktop.org/software/systemd/man/257/systemd.service.html) · [systemd process sandboxing](https://www.freedesktop.org/software/systemd/man/257/systemd.exec.html)

The extra model copy needs about 3.03 GB on disk. The guest had about 24 GiB free after the smoke test. The smoke process measured 4.68 GiB RSS while resident. Sustained service memory and host impact need measurement because the smoke was brief. Check current guest space and port availability, and use owner-reviewed host availability, swap rates and service health for the activation window. Stop on host available memory below 4 GiB, sustained new swapping or production impact. The unit starts with a local endpoint that other guest processes can reach.

The guest preflight at 16:40 EST found about 24 GiB free on disk, 7,508 MiB available RAM, zero guest swap activity, and port 8080 free. The owner-supplied host dashboard at 16:42 EST showed 6.71% CPU, 0.72% I/O delay, 17.18 GiB RAM used of 31.17 GiB, and 3.70 GiB swap occupied of 8 GiB. The difference between total and reported used RAM was 13.99 GiB. That dashboard reports swap occupancy. Live host swap rates and service health remain separate observations.

## Activation results

The owner executed the privileged installation. Both installed binaries and the model staging copy passed their SHA-256 checks. Systemd verified the draft unit and started the service at 16:47:19 EST. After successful streaming checks, the script enabled the unit at 16:47:25 EST. Independent guest SSH verification at 16:49 EST found it active with zero restarts, enabled at boot, and listening exclusively on `127.0.0.1:8080`. The installed unit matched the repository draft. The service runs as `oracle-inference` with its dedicated group, a locked password, and `nologin`. The model directory is restricted to root and the service group.

`GET /health` returned healthy. The service reported the approved model path, context of 2,048 tokens, and one slot. Both six-token Spanish streams completed and reported zero reasoning output and zero cached prompt tokens. First-content latency was 1.13–1.14 seconds and end-to-end latency was 1.77–1.86 seconds. Generation was 6.78–7.73 tokens/s in these two checks, below the 8 tokens/s target. Sustained generation and P95 need separate measurement. The startup journal showed the disabled cache and the existing web UI flag alias. The service automatically disabled idle-slot caching because RAM prompt caching is off.

The owner's host `free -h` sample showed 12 GiB available and 3.7 GiB swap occupied. Across five live `vmstat 1 6` intervals, host swap-in and swap-out rates were zero. The guest had 5,588 MiB available and around 4.68 GiB process RSS at post-check. Its cumulative swap-out counter rose by three pages during activation, then remained at three across the follow-up sample with zero live swap-in or swap-out. SSH, nftables, and the QEMU guest agent were active and systemd reported no failed units. Production application health and reboot behavior were outside these checks.

The checks used `systemd-analyze verify`, `systemctl`, `journalctl`, `sha256sum`, `ss`, `ps`, `free`, `vmstat`, and the Python stream probe. [Raw activation evidence](../../benchmarks/results/qwen35-4b-systemd-activation-2026-12-02.json)

## Installation after approval

Stage the draft unit and the existing `loopback_smoke.py` in a fresh private directory on Oracle over the authorized SSH connection. Set `build_workspace` to the verified guest build directory and `stage` to that private directory. Run the privileged commands as the owner with interactive sudo. Confirm the clean snapshot already recorded in the project and retain the original staged binaries, verified model, and smoke report.

```bash
set -euo pipefail
export LC_ALL=C
build_workspace='<verified-build-workspace>'
stage='<private-staging-directory>'
release='/opt/oracle/llama.cpp/v1.1.0-1715275'
model='Qwen3.5-4B-Q4_K_M.gguf'
unit='/etc/systemd/system/oracle-inference.service'
test -z "$(ss -H -ltn 'sport = :8080')"
for path in /opt/oracle /var/lib/oracle "$unit"; do
  test ! -e "$path" && test ! -L "$path" || exit 1
done
if getent passwd oracle-inference || getent group oracle-inference; then exit 1; fi
test "$(df -PB1 /var/lib | awk 'NR == 2 {print $4}')" -ge 3100000000
(
  cd "$build_workspace"
  sha256sum --check <<'ORACLE_EXPECTED_SHA'
d1edc0102daaab19e533c487d6d9805e87573c6f5d8ce1dc9ff0a690d79967e0  build/bin/llama-server
bd812921da7fd74b3351e2ded89d8b0bd0e1fa08f09bd1fa839f450ea05d0b6f  build/bin/llama-bench
217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14  models/Qwen3.5-4B-Q4_K_M.gguf
ORACLE_EXPECTED_SHA
)

sudo useradd --system --user-group --no-create-home \
  --home-dir /nonexistent --shell /usr/sbin/nologin oracle-inference
sudo install -d -o root -g root -m 0755 "$release/bin" /var/lib/oracle
sudo install -o root -g root -m 0755 \
  "$build_workspace/build/bin/llama-server" "$build_workspace/build/bin/llama-bench" \
  "$release/bin/"
(
  cd "$release/bin"
  sha256sum --check <<'ORACLE_INSTALLED_SHA'
d1edc0102daaab19e533c487d6d9805e87573c6f5d8ce1dc9ff0a690d79967e0  llama-server
bd812921da7fd74b3351e2ded89d8b0bd0e1fa08f09bd1fa839f450ea05d0b6f  llama-bench
ORACLE_INSTALLED_SHA
)
sudo install -d -o root -g oracle-inference -m 0750 /var/lib/oracle/models
sudo install -o root -g oracle-inference -m 0640 \
  "$build_workspace/models/$model" "/var/lib/oracle/models/$model.part"
printf '%s  %s\n' 217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14 \
  "/var/lib/oracle/models/$model.part" | sudo sha256sum --check
sudo mv -T -- "/var/lib/oracle/models/$model.part" "/var/lib/oracle/models/$model"
sudo -u oracle-inference test -r "/var/lib/oracle/models/$model"
sudo -u oracle-inference test ! -w "/var/lib/oracle/models/$model"
sudo passwd -S oracle-inference
sudo install -o root -g root -m 0644 "$stage/oracle-inference.service" "$unit"
sudo systemd-analyze verify "$unit"
sudo systemctl daemon-reload
sudo systemctl start oracle-inference.service
```

## Verification and boot enablement

Continue in the same Bash session. Poll for model readiness, require exactly one listener at `127.0.0.1:8080`, and check that the service's main process runs as the dedicated account. Reuse the smoke script's HTTP functions to check the running service without starting a second process. Keep the output with the service's journal and guest resource sample. Enable the unit only after these checks succeed. [systemd verify](https://www.freedesktop.org/software/systemd/man/257/systemd-analyze.html)

```bash
systemctl is-active oracle-inference.service
pid=$(systemctl show --property=MainPID --value oracle-inference.service)
test "$(ps -o user:32= -p "$pid" | xargs)" = oracle-inference
python3 -B - "$stage/loopback_smoke.py" <<'ORACLE_SERVICE_CHECK'
import hashlib
import http.client
import json
import runpy
import signal
import sys
import time

smoke = runpy.run_path(sys.argv[1])
signal.signal(signal.SIGALRM, smoke["raise_timeout"])
for attempt in range(60):
    try:
        status, health = smoke["read_json"]("/health")
        if status == 200 and health.get("status") == "ok":
            break
        if status != 503:
            raise RuntimeError(f"Unexpected health response: {status}, {health}")
    except (OSError, http.client.HTTPException):
        pass
    time.sleep(0.5)
else:
    raise TimeoutError("Oracle did not become ready")
if smoke["listeners"]() != ["127.0.0.1:8080"]:
    raise RuntimeError("Unexpected listener")
props = smoke["get_json"]("/props")
if (props["total_slots"], props["default_generation_settings"]["n_ctx"]) != (1, 2048):
    raise RuntimeError("Unexpected slot count or context size")
template_hash = hashlib.sha256(props["chat_template"].encode()).hexdigest()
if template_hash != "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715":
    raise RuntimeError("Unexpected chat template")
model_id = smoke["get_json"]("/v1/models")["data"][0]["id"]
for _ in range(2):
    result = smoke["stream_chat"](model_id)
    smoke["verify_chat"](result)
    print(json.dumps(result))
ORACLE_SERVICE_CHECK
systemctl show oracle-inference.service -p User -p Group -p MainPID -p NRestarts
sudo journalctl -u oracle-inference.service --lines=25 --no-pager
free -m
awk '/^pswp(in|out) /' /proc/vmstat
sudo systemctl enable oracle-inference.service
systemctl is-enabled oracle-inference.service
```

## Rollback

If startup or verification fails, stop and disable the new unit to release model memory and the port. Preserve its journal and report, then verify that port 8080 is free and SSH, nftables, and the guest agent are active.

```bash
sudo systemctl stop oracle-inference.service
sudo systemctl disable oracle-inference.service
test -z "$(ss -H -ltn 'sport = :8080')"
systemctl is-active ssh qemu-guest-agent nftables
```

For full removal, review the exact paths created by the batch and obtain removal approval. The unit file can then be removed and systemd reloaded. Remove the two promoted binaries, the installed model or its partial copy, the now-empty deployment directories, and the dedicated account and group if present. Preserve the original build workspace and verified weight. The owner controls any snapshot rollback.
