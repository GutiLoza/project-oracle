# Phase 02 deployment proposal

## Decision

Build the official llama.cpp **v1.1.0** release at commit `171527522610996f5f0acf12334e185156ca8f44` inside the Debian guest. Compile for the guest's visible CPU flags and keep the release and its build evidence versioned. A portable binary would be a separate comparison if measurements justify it. Compiling with `GGML_NATIVE=ON` uses the guest's CPU capabilities and may limit portability to other hosts. The release was marked current at review. [Release](https://github.com/ggml-org/llama.cpp/releases/tag/v1.1.0) · [CPU build guide at the pinned commit](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/docs/build.md) · [Build options](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/CMakeLists.txt)

The pinned source recognizes the published GGUF architecture names `qwen35` and `smollm3`. Loading the exact weights, template rendering and effective non-thinking behavior will be checked on the guest after approval. [Pinned architecture registry](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/src/llama-arch.cpp) · [Pinned model loader](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/src/llama-model.cpp)

## Batch 1 build

**Purpose and scope.** Refresh signed Debian APT metadata, install the three pinned build prerequisites and their dependencies, fetch the exact upstream llama.cpp source, and build and verify `llama-server` and `llama-bench` in a private unprivileged workspace. Owner interaction is required for the two real `sudo` APT commands. This batch ends with a staged binary pair and its recorded provenance.

**Execution record.** The owner verified the clean `pre-inference-baseline` snapshot and approved this batch on December 2, 2026. Both staged binaries passed verification. See the [build results](../phase-02-discovery.md#batch-1-build-results) for hashes and resource observations. Use owner-reviewed monitoring for sustained work. Stop for host available memory below 4 GiB, sustained new swapping or a production impact.

**Dependencies.** `build-essential` supplies GCC/G++, Make, headers and linker tools. CMake configures the build. Git fetches the tag and checks the exact commit. Installed CA certificates cover transport for Git. Installed Python 3.13 supports future HTTP and benchmarking tasks with its standard library. OpenBLAS is deferred until prompt-processing evidence justifies it. Curl, jq, sysstat, Ninja, venv, pytest and third-party Python packages are deferred. This release vendors its HTTP implementation. OpenSSL, UI fetching and external compute backends are disabled for the baseline build. [Pinned ggml options](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/ggml/CMakeLists.txt) · [Pinned server build](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/server/README.md#build)

| Dependency | Proposed or observed version |
| --- | --- |
| build-essential | `12.12` |
| GCC/G++ 14 | `14.2.0-19`, simulated compiler packages |
| Make | `4.4.1-2`, simulated dependency |
| CMake | `3.31.6-2` |
| Git | `1:2.47.3-0+deb13u1` |
| Python 3 | `3.13.5-1`, already installed |
| ca-certificates | `20250419+deb13u1`, already installed |
| llama.cpp | `v1.1.0`, commit `171527522610996f5f0acf12334e185156ca8f44` |

**Package steps.** Run in Bash on the guest as the administrator after approval. Use the same session for both blocks. APT refresh contacts the configured Debian repositories. Compare the saved simulation against the [54-package dependency register](../../configs/inference/debian13-build-packages.tsv) before proceeding with interactive installation. If a version is unavailable or the refreshed transaction differs from the reviewed version set and its zero upgrades and removals, stop and review the new transaction with the owner.

```bash
set -euo pipefail
export LC_ALL=C
umask 077
mkdir -p "$HOME/oracle-build"
work=$(mktemp -d "$HOME/oracle-build/v1.1.0.XXXXXX")
printf 'Build workspace %s\n' "$work"
dpkg-query -W -f='${binary:Package}\t${Version}\t${db:Status-Abbrev}\n' > "$work/packages-before.tsv"
apt-mark showmanual > "$work/manual-before.txt"
sudo apt-get update -o APT::Update::Error-Mode=any
apt-get -s -o Debug::NoLocking=true install --no-install-recommends --no-remove \
  build-essential=12.12 cmake=3.31.6-2 git=1:2.47.3-0+deb13u1 \
  | tee "$work/apt-simulation.txt"
{
  printf 'package\tversion\n'
  awk '/^Inst / { sub(/^\(/, "", $3); print $2 "\t" $3 }' "$work/apt-simulation.txt" | sort
} > "$work/proposed-packages.tsv"
```

```bash
sudo apt-get install --no-install-recommends --no-remove \
  build-essential=12.12 cmake=3.31.6-2 git=1:2.47.3-0+deb13u1
dpkg-query -W -f='${binary:Package}\t${Version}\t${db:Status-Abbrev}\n' > "$work/packages-after.tsv"

commit=171527522610996f5f0acf12334e185156ca8f44
git clone --depth 1 --single-branch --branch v1.1.0 \
  https://github.com/ggml-org/llama.cpp.git "$work/source"
test "$(git -C "$work/source" rev-parse HEAD)" = "$commit"
git -C "$work/source" rev-parse HEAD > "$work/source-commit.txt"

cmake -S "$work/source" -B "$work/build" -G 'Unix Makefiles' \
  -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_IS_DEV=OFF \
  -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=ON -DGGML_CPU=ON \
  -DGGML_BACKEND_DL=OFF -DGGML_CUDA=OFF -DGGML_VULKAN=OFF \
  -DGGML_METAL=OFF -DGGML_SYCL=OFF -DGGML_RPC=OFF -DGGML_BLAS=OFF \
  -DGGML_OPENMP=ON -DGGML_OPENMP_FETCH=OFF -DGGML_CCACHE=OFF \
  -DLLAMA_OPENSSL=OFF -DLLAMA_CONNECT=OFF \
  -DLLAMA_BUILD_APP=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF \
  -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_SERVER=ON 2>&1 | tee "$work/configure.log"
nice -n 10 cmake --build "$work/build" --parallel 2 \
  --target llama-server llama-bench 2>&1 | tee "$work/build.log"
```

**Verification.** Save the configuration cache, compile commands, APT inventories, and results of the checks below. Inspect the output for the source revision, intended native CPU flags, successful OpenMP detection, CPU-only device selection and resolved system libraries. Keep APT source configuration and build logs containing local paths private. Top-level versions are pinned. The captured package inventory identifies the transitive versions for replay from matching Debian archives. Build hashes identify the binaries from this build.

```bash
server="$work/build/bin/llama-server"
bench="$work/build/bin/llama-bench"
{
  gcc --version
  g++ --version
  make --version
  cmake --version
  git --version
  "$server" --version
  "$bench" --version
  "$server" --list-devices
  ldd "$server" "$bench"
  sha256sum "$server" "$bench"
} 2>&1 | tee "$work/build-evidence.txt"
"$server" --help > "$work/llama-server-help.txt" 2>&1
"$bench" --help > "$work/llama-bench-help.txt" 2>&1
ss -H -ltn 'sport = :8080'
systemctl --failed --no-pager
```

**Expected impact and risks.** APT adds a compiler toolchain and libraries on the guest. The existing APT lists resolved 54 additions with zero upgrades and removals. Fetching source and compiling consumes network bandwidth, disk, CPU and memory. The build runs at lower scheduler priority with two jobs to limit contention. Stamp the run with the host baseline and check host health during the build. If the install, source check or build fails, preserve the logs and stop to diagnose before promoting an artifact.

**Rollback.** Stop the build if it is running. Preserve its audit evidence and remove only the named per-build workspace once reviewed. If package rollback is needed, compare the before and after inventories and APT history. Simulate removal of the exact new packages, verify that pre-existing packages and services are outside the transaction, then obtain removal approval. The owner may instead restore the confirmed snapshot with separate approval for the interruption. Verify the pre-change package inventory, SSH access, and guest service status afterward.

## Model smoke and later service proposal

The primary Qwen3.5-4B Q4_K_M passed the [temporary loopback smoke test](../benchmarks/qwen35-4b-loopback-smoke.md). The inspected weight remains in the administrator-owned guest workspace. Its revision, license declaration, byte count and SHA-256 are in the [manifest](../../configs/inference/models.json). For later models, stage each from its immutable HTTPS URL to disk, verify byte count and SHA-256, and test the exact artifact in isolation with its native chat template.

The [Batch 3 proposal](phase-02-systemd-approval.md) records the exact unit, installation, verification, and rollback for persistent runtime.

| Guest location or identity | Proposed ownership and purpose |
| --- | --- |
| `~/oracle-build/v1.1.0.*` | Administrator-owned build and audit workspace |
| `/opt/oracle/llama.cpp/v1.1.0-1715275/bin/` | Root-owned executables, mode `0755` |
| `/var/lib/oracle/models/` | Root-owned, group `oracle-inference`, mode `0750`. Verified weights `0640`, readable by the service. |
| `/etc/systemd/system/oracle-inference.service` | Root-owned unit, mode `0644`. Logs in journald. |
| `oracle-inference` | System user and group, locked password, `/usr/sbin/nologin`, no sudo membership or write access to binaries and weights |

Provision the account and unit only in their approved batch. The proposed unit runs as `User=oracle-inference` and `Group=oracle-inference`, uses `Type=exec`, and sets `NoNewPrivileges=yes`, `PrivateTmp=yes`, `PrivateDevices=yes`, `ProtectHome=yes`, and `ProtectSystem=strict`. Use `Restart=on-failure` with a short delay and a start limit. Health comes from a successful `GET /health`, since an executed process may still be loading its model. Verify the unit before loading it, prove the socket is IPv4 loopback only, and perform health and streaming checks from the guest. Use the journal, process measurements, and a controlled failure to verify recovery later. [systemd service sandboxing](https://www.freedesktop.org/software/systemd/man/259/systemd.exec.html) · [Pinned server documentation](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/server/README.md)

The proposed persistent service command uses the flags validated in the temporary loopback smoke and paths for the separately approved deployment.

```bash
/opt/oracle/llama.cpp/v1.1.0-1715275/bin/llama-server \
  --model /var/lib/oracle/models/Qwen3.5-4B-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8080 --threads 4 --threads-batch 4 \
  --ctx-size 2048 --n-predict 128 --temp 0.7 --parallel 1 \
  --n-gpu-layers 0 --fit off --jinja --reasoning off \
  --no-cache-prompt --cache-ram 0 --sleep-idle-seconds -1 \
  --offline --no-agent --no-webui --cors-origins localhost
```

Send `stream: true`, `max_tokens: 128`, `temperature: 0.7`, and `cache_prompt: false` in controlled chat requests. Verify effective settings with the server's logs, rendered prompt and a repeated probe. Keep the in-request KV cache required for decoding and disable prompt reuse across requests. Reject template overflow in the controlled harness. Measure runtime and request limits separately. The server's `--timeout` is an HTTP read/write timeout. The proposed 25-second end-to-end deadline and bounded admission are gateway test requirements. Keep agent tooling, network downloads during inference, model routing and response caching disabled.

The smoke test measures startup, memory and basic text streaming. Rollback for the persistent deployment is to stop and disable the Oracle unit, remove that unit and reload systemd, then remove the identified binaries, model and account if approved. Verify port 8080 is unused and the original SSH/service inventory still holds.

## Verification after the smoke test

The [primary warm HTTP benchmark](../benchmarks/qwen35-4b-deployed-http.md) measured five repetitions each at 32, 64 and 128 output tokens against the deployed service. The [standalone throughput baseline](../benchmarks/qwen35-4b-llama-bench.md) measured the primary model at four threads with six workloads and 30 samples. The [thread sweep](../benchmarks/qwen35-4b-thread-sweep.md) measured one to four threads on the same model. The Qwen3.5-2B comparison and the SmolLM3-3B screening measured the first two alternatives and produced paired responses for human review. The 0.8B candidate and final reliability testing are pending. [2B comparison](../benchmarks/qwen35-2b-comparison.md) · [SmolLM3 screening](../benchmarks/smollm3-screening.md)

With no server model resident, run `llama-bench` on one model at a time using `-p 128,256,512 -n 32,64,128 -r 5 -t 4 -ngl 0 -o jsonl` after checking the compiled help and emitted rows. Save the raw per-repetition results. Sweep one to four threads on finalists. Then measure streamed HTTP separately with each native chat template, the same synthetic messages, and explicit settings. Use guest process RSS/PSS, guest CPU and swap counters, and synchronized owner-reviewed host measurements. Check startup readiness, latency and failures, and only then begin the quality comparison and controlled concurrency and cancellation tests. [Pinned llama-bench documentation](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/llama-bench/README.md)

The [Oracle-Bench v1 corpus](../benchmarks/oracle-bench-v1.md) fixes the approved casual persona and the matched quality protocol. A later phase can explore opt-in, owner-reviewed chat feedback and player preferences as request context. Keep player preferences scoped to that player and review candidate server facts before reuse. Treat player messages as untrusted input when selecting relevant context.
