# Phase 02 discovery

*December 2, 2026*

## SSH reachability

Fresh public-key SSH succeeded as the administrative user on the Oracle guest after nftables activation. The initial sandboxed socket attempt returned `Operation not permitted`. A narrowly scoped escalated tool call reached the guest with strict known-host checking, public-key-only authentication, password prompts disabled and connection sharing disabled.

```sh
ssh-keygen -F '<oracle-guest-ip>'
ssh -i '<oracle-identity-path>' -o IdentitiesOnly=yes -o BatchMode=yes \
  -o PreferredAuthentications=publickey -o StrictHostKeyChecking=yes \
  -o UpdateHostKeys=no -o ControlMaster=no -o ControlPath=none \
  -o ClearAllForwardings=yes -o ConnectTimeout=8 -o ConnectionAttempts=1 \
  -o RequestTTY=no '<admin>@<oracle-guest-ip>' 'LC_ALL=C sh -s'
```

## Guest inventory

| Check | Observed |
| --- | --- |
| Operating system | Debian 13.8 trixie, amd64, Linux `6.12.118+deb13-amd64`, KVM |
| CPU | 4 online vCPU, Intel Core i7-8700 exposed to guest. AVX, AVX2, FMA, F16C, BMI2 and SSE4.2 present. Guest topology gives no evidence of host CPU pinning. |
| Idle resources | 7,947 MiB guest memory total, 7,600 MiB available, 346 MiB used at the sample. Guest reports 1,721 MiB swap with 0 used and no swap activity over the two live one-second intervals. CPU idle was 100% in those intervals. |
| Filesystems | 32 GiB virtual disk, about 27 GiB available on root ext4, about 1.7 GiB swap partition, 3.9 GiB tmpfs at `/tmp`. Use disk-backed directories for build and weight staging. |
| Networking | Loopback and guest interface up. Guest IPv4, default route and configured DNS address matched the handoff. Only link-local IPv6 was observed on the guest interface. Exact addresses belong in private configuration. |
| Services and sockets | SSH and QEMU guest agent running. nftables active (exited) and enabled. No failed units observed. The only TCP/UDP listeners shown were SSH on IPv4 and IPv6 wildcards. Port 8080 was free at the time of inspection. |
| Installed dependencies | Python `3.13.5-1`, CA certificates `20250419+deb13u1`, systemd `257.13-1~deb13u1`. Git, CMake, the build toolchain, curl, jq, sysstat and venv were absent. |
| APT simulation | The three proposed top-level packages resolved to 54 new packages total, with zero upgrades and zero removals under the guest's existing APT lists. |
| Deployment namespace | Proposed service account and group, `/opt/oracle`, `/var/lib/oracle`, and the unit path were absent at inspection. |

Guest commands included `hostname`, `id -un`, `date -u`, `cat /etc/os-release`, `uname -r`, `dpkg --print-architecture`, `systemd-detect-virt`, `lscpu`, `uptime`, `free -m`, `vmstat 1 3`, `cat /proc/swaps`, `lsblk`, `df -hT`, `dpkg-query`, `apt-cache policy`, `apt-get -s -o Debug::NoLocking=true install --no-install-recommends`, `ip -brief address`, `ip route`, `ip -6 route`, a resolver configuration read, `systemctl is-enabled`, `systemctl show nftables`, `systemctl list-units`, `systemctl --failed`, `ss` and `getent`. The first swap command, `swapon --show --bytes`, was unavailable in the SSH shell's PATH. `/proc/swaps` supplied the device evidence on the follow-up.

## Prerequisites and security

- The owner verified snapshot `pre-inference-baseline`, created December 2, 2026 at 16:13:14 EST, with successful guest filesystem freeze/thaw and RAM state excluded. The owner-supplied host task summary also showed the successful snapshot task. Record this snapshot as the guest recovery point.
- At approximately 16:15 EST the owner-supplied dashboard showed 2.99% host CPU, 0.63% I/O delay, 11.63 GiB RAM used of 31.17 GiB, and 3.70 GiB swap occupied of 8 GiB. The difference between total and reported used RAM was 19.54 GiB. The owner said to proceed with the bounded build after reviewing these readings. Host `MemAvailable`, live host swap rates, and application health were unmeasured during this build. Collect them for sustained inference tests.
- The guest service state and socket inventory establish the local observations above. Effective nftables rules, password authentication as reported in the handoff, and OPNsense NAT and floating rules remain items for the separate security review. The IPv6 wildcard shown by SSH is a local listen socket. IPv6 reachability beyond the guest was untested.
- Confirm guest outbound connectivity to its Debian mirrors and GitHub during the approved build prep. The guest's DNS configuration and cached APT candidates establish local configuration and package resolution. The actual APT and Git transfers verify outbound connectivity.
- A localhost socket is reachable by other processes on the guest. Keep the server single-tenant and offline with its web UI and agent capabilities disabled. A later gateway needs its own authentication decision. The Minecraft Java version or a declared evaluation version is needed before writing version-dependent reference answers. Obtain the version from the owner.

## Benchmark implications

- At 8 tokens/s, 128 tokens take about 16 seconds of decoding alone. Treat 128 as a cap and report latency by output length. Measure the representative workload at the stated P95 targets and retain full-length stress results.
- One llama-server slot controls inference parallelism. The request policy also needs bounded admission and a deadline. The proposed gateway test uses one active request, one waiting request and an immediate overload response. The proposed 25-second request budget starts at arrival and includes waiting. Prove upstream cancellation with slot and CPU observations since a client deadline can elapse while upstream continues working.
- Use each model's native template with the same user/system messages and matched effective sampling, context and cache policy. Quantization publishers differ for the two smaller Qwen models. Record this as a comparison variable and validate effective templates and emitted tokens before reporting comparability.
- Define cold process startup as time from launch to readiness, with warmup and the OS page-cache condition recorded. A process restart can reuse cached model pages. Record warm HTTP streaming TTFT separately, from request start to the first nonempty generated content delta. Ignore role-only and heartbeat events. Keep queue wait and completion latency separately.
- For the final normal-request run, report raw failures and a confidence bound along with the observed rate. For 300 successes in 300 independent trials, the exact one-sided 95% lower bound is about 99.01%. Correlated requests weaken that interpretation. Keep deliberate overload tests separate.

## Batch 1 build results

Completed guest inventory, public upstream review, and the first deployment plan. The owner verified the snapshot and approved Batch 1 on December 2, 2026. At 16:15 EST a second fresh key-only login succeeded and the repeated APT simulation matched all 54 approved package/version pairs.

Interactive APT completed. A before/after package comparison verified all 54 additions at their approved versions, with zero upgrades and removals. The pinned v1.1.0 checkout matched commit `171527522610996f5f0acf12334e185156ca8f44`. CMake configured a CPU-only release with GCC/G++ 14.2.0, `-march=native`, OpenMP 4.5, and UI fetching and external backends disabled. CMake reported the generic `FETCHCONTENT_FULLY_DISCONNECTED` variable unused. Rerunning configuration with the effective project-specific options cleared that warning. The server target linked an empty UI stub, as expected from the disabled UI settings.

The two-job lower-priority compilation started at 16:20:28 EST. Both binaries linked by 16:25:49 EST. The private guest workspace occupied 361 MiB. Release/version and help commands ran for both binaries. All 20 planned server and six benchmark option names appeared in their help output. `llama-server --list-devices` listed no offload devices and `ldd` resolved all system libraries for both binaries.

| Binary | Size (bytes) | SHA-256 |
| --- | ---: | --- |
| `llama-server` | 18,750,848 | `d1edc0102daaab19e533c487d6d9805e87573c6f5d8ce1dc9ff0a690d79967e0` |
| `llama-bench` | 13,344,664 | `bd812921da7fd74b3351e2ded89d8b0bd0e1fa08f09bd1fa839f450ea05d0b6f` |

Guest memory available was about 6.53 GiB or higher in the build samples and 7,548 MiB after the build. Guest swap-in and swap-out counters stayed at zero. Post-build SSH, QEMU guest agent, and nftables were active. No failed systemd units or listener on port 8080 were observed.

Commands executed included the approved APT refresh and pinned install, package inventory delta, `git clone` and `git rev-parse HEAD`, CMake configure and two-target compilation, binary `--version`, `--help`, and server `--list-devices`, plus `ldd`, `sha256sum`, `stat`, `du`, `free`, `df`, `ss` and systemd health checks. Build logs and raw package inventories are in the private guest workspace. The [build plan](architecture/phase-02-deployment.md) documents reproduction and rollback.

**Follow-up.** The primary model download and temporary loopback test passed after separate approval. The [smoke-test report](benchmarks/qwen35-4b-loopback-smoke.md) records the model load, template and streaming observations. The [service activation](architecture/phase-02-systemd-approval.md#activation-results) then passed. Sustained host measurements and full benchmarking remain pending.
