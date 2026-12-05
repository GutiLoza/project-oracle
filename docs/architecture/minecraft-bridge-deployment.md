# Always-on Minecraft bridge deployment

## Purpose and scope

Run Oracle's public Minecraft bridge on the Minecraft VM. Vanilla clients continue to use ordinary chat. The bridge polls the existing instance-local AMP endpoint and sends literal public replies with the player named. A dedicated SSH identity connects the Minecraft VM to the existing loopback model endpoint on the Oracle VM. Both systemd units run as the unprivileged `oracle-bridge` account on Minecraft. The plan uses the existing network path and tools. The CPU-only inference unit and the Minecraft game process do not need to restart.

The bridge keeps one active model request and one waiting request, with a 20-second deadline measured from the AMP event. It needs a generated fallback reserve in both languages before first admission. It replenishes low reserves when idle and cancels a refill when a player request arrives. This initial service candidate sends a single final reply per admitted request. If a service is unreachable or capacity is exhausted, the bridge may miss a request. It does not replay old requests or retry an unacknowledged console command after reconnecting. The journal records operational events without player names, chat text, or credentials.

The owner gave the project a green light for an always-on bridge. Obtain explicit installation approval for the new VM-to-VM SSH access, dedicated AMP credential, and two unit files below. The owner uses interactive sudo on both guests. The bridge keeps the raw model listener on IPv4 loopback. [OpenSSH server options](https://man.openbsd.org/sshd_config.5) · [systemd credentials](https://www.freedesktop.org/software/systemd/man/256/systemd.exec.html#LoadCredential=ID:PATH)

## Stage and verify the route

Use private staging paths and replace all angle-bracket values. Before provisioning, verify the original services are healthy, confirm the Minecraft instance's local AMP origin, the accepted SSH entry point on Oracle, both guests' Python, curl and OpenSSH versions, and at least 4 GiB of available host memory. Check that the new account names, unit names and files are unused. Abort if an existing access rule blocks the route or any value differs from the approved deployment plan. Keep the owner's existing verified SSH session open when reloading sshd.

On the **Minecraft VM**, create the service identity and its new key. Transfer only the `.pub` key to the Oracle VM through the owner's authorized mechanism.

```bash
sudo useradd --system --user-group --create-home --home-dir /var/lib/oracle-bridge \
  --shell /usr/sbin/nologin oracle-bridge
sudo install -d -o oracle-bridge -g oracle-bridge -m 0700 /var/lib/oracle-bridge/.ssh
sudo -u oracle-bridge ssh-keygen -q -t ed25519 -N '' -f /var/lib/oracle-bridge/.ssh/model_ed25519
sudo -u oracle-bridge cat /var/lib/oracle-bridge/.ssh/model_ed25519.pub
sudo install -d -o root -g root -m 0755 /etc/oracle-bridge /opt/oracle-bridge
sudo install -o root -g root -m 0644 '<verified-known-hosts-file>' /etc/oracle-bridge/known_hosts
```

The known-hosts entry uses the alias `oracle-model-host` and the Oracle public host key already verified by the owner. Compare its fingerprint with the existing trusted copy independently before installing it.

On the **Oracle VM**, create a separate tunnel-only account. Stage the new public key with the following options before its key type and value. Scope the source to the Minecraft VM's confirmed address as seen by Oracle's SSH server.

```text
from="<minecraft-ssh-source-address>",restrict,port-forwarding,permitopen="127.0.0.1:8080" ssh-ed25519 <new-public-key>
```

Stage the following sshd fragment privately and install it under the dedicated name below. The account's effective configuration must allow only local TCP forwarding to the model, with no shell or subsystem sessions. Keep existing SSH login policy intact.

```text
Match User oracle-model-forward
    PubkeyAuthentication yes
    AuthenticationMethods publickey
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AuthorizedKeysFile /etc/ssh/authorized_keys/%u
    AllowTcpForwarding local
    PermitOpen 127.0.0.1:8080
    AllowStreamLocalForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTTY no
    PermitTunnel no
    MaxSessions 0
Match all
```

```bash
sudo useradd --system --user-group --no-create-home --home-dir /var/lib/oracle-model-forward \
  --shell /usr/sbin/nologin oracle-model-forward
sudo install -d -o root -g root -m 0755 /etc/ssh/authorized_keys
sudo install -o root -g root -m 0644 '<staged-authorized-public-key-line>' \
  /etc/ssh/authorized_keys/oracle-model-forward
sudo install -o root -g root -m 0644 '<staged-sshd-fragment>' \
  /etc/ssh/sshd_config.d/90-oracle-model-forward.conf
sudo /usr/sbin/sshd -t
sudo /usr/sbin/sshd -T -C 'user=oracle-model-forward,host=<minecraft-host>,addr=<minecraft-ssh-source-address>'
sudo systemctl reload ssh.service
```

Run the reload only after the syntax and effective policy checks pass. Verify that a fresh owner login still works. `MaxSessions 0` preserves the specific forwarding channel while excluding interactive and subsystem use. [OpenSSH server options](https://man.openbsd.org/sshd_config.5#MaxSessions)

## Install and validate on Minecraft

Create a separate instance-local AMP service account with the standing Oracle role's `ReadConsole` and `SendConsoleInput` permissions. This grant permits general console commands on this instance. The bridge emits only validated `tellraw` commands. Enter a new password locally through the terminal and AMP UI. Keep the credential outside the repository, shell arguments, and chat.

```bash
sudo -v
set -o pipefail
systemd-ask-password 'Oracle bridge AMP password' | \
  sudo -n sh -c 'umask 077 && set -C && cat > /etc/oracle-bridge/amp-password'
sudo chmod 0400 /etc/oracle-bridge/amp-password
sudo install -o root -g root -m 0644 '<verified-oracle-minecraft-bridge.pyz>' \
  /opt/oracle-bridge/oracle-minecraft-bridge.pyz
sudo install -o root -g root -m 0644 '<rendered-oracle-model-tunnel.service>' \
  /etc/systemd/system/oracle-model-tunnel.service
sudo install -o root -g root -m 0644 '<rendered-oracle-minecraft-bridge.service>' \
  /etc/systemd/system/oracle-minecraft-bridge.service
sudo systemd-analyze verify /etc/systemd/system/oracle-model-tunnel.service \
  /etc/systemd/system/oracle-minecraft-bridge.service
sudo systemctl daemon-reload
sudo systemctl start oracle-model-tunnel.service
sudo -u oracle-bridge curl -fsS --max-time 3 --unix-socket /run/oracle-model-tunnel/model.sock \
  http://127.0.0.1:8080/health
```

Render the staged units from the [tunnel template](../../configs/systemd/oracle-model-tunnel.service) and [bridge template](../../configs/systemd/oracle-minecraft-bridge.service). Substitute the verified Oracle SSH host, loopback AMP port, and AMP service account. Verify the archive digest against the one recorded for the installed build. Check the socket directory is mode 0700 and the socket mode 0600. Before starting the bridge, verify through the new restricted identity that SSH shell and forwarding to another port fail. Keep the original inference listener on `127.0.0.1:8080`.

```bash
sudo systemctl start oracle-minecraft-bridge.service
sudo journalctl -u oracle-minecraft-bridge.service -u oracle-model-tunnel.service --since now -f
```

Once the journal reports `bridge_listening`, send one synthetic Minecraft question and verify one labeled public reply, no replay of old chat, and a second player's visibility when available. Then interrupt only the new model forward with `sudo systemctl restart oracle-model-tunnel.service`, wait for the private socket to return, and verify another fresh reply. Verify the new unit survives a restart of the bridge process. AMP poll loss and lost reply acknowledgments have local fixture coverage. Avoid deliberately restarting Minecraft or AMP as a deployment test. Stop on host available memory below 4 GiB, new sustained swap activity, duplicate replies, or degradation in either existing service.

```bash
sudo systemctl enable oracle-model-tunnel.service oracle-minecraft-bridge.service
```

## Rollback

On Minecraft, disable and stop the bridge and its tunnel. Verify both units inactive and the Unix socket absent. Disable the dedicated AMP account in the instance UI. Remove the two installed templates and the source credential file if unneeded. Keep the service key on Minecraft until access has been revoked on Oracle, then remove that service identity in a separate cleanup if desired.

```bash
sudo systemctl disable --now oracle-minecraft-bridge.service oracle-model-tunnel.service
sudo systemctl is-active oracle-minecraft-bridge.service oracle-model-tunnel.service
sudo rm -- /etc/systemd/system/oracle-minecraft-bridge.service \
  /etc/systemd/system/oracle-model-tunnel.service /etc/oracle-bridge/amp-password
sudo systemctl daemon-reload
```

On Oracle, revoke the new public key and remove the dedicated fragment. Validate configuration before reloading again. Confirm that the original SSH login and the unmodified model service remain available. Check the existing Minecraft instance and confirm the bridge no longer responds.

```bash
sudo rm -- /etc/ssh/authorized_keys/oracle-model-forward /etc/ssh/sshd_config.d/90-oracle-model-forward.conf
sudo /usr/sbin/sshd -t
sudo systemctl reload ssh.service
systemctl is-active oracle-inference.service
ss -H -ltn 'sport = :8080'
```

## Evidence for a model or hardware change

Keep the current 4B model and VM allocation for the first bridge rollout so availability and model changes can be measured separately. The 2B candidate has a documented synthetic speed advantage on this hardware. Run a matched, blinded set of short Spanish and English character prompts that includes reviewed facts, casual chat, jokes, and unobservable events. Compare client latency and timeout frequency with reviewed accuracy, tone, and language. Switch candidates only if the quality and speed benefits hold together. A temporary candidate service run needs an approved maintenance window and rollback. [2B comparison](../benchmarks/qwen35-2b-comparison.md)

If real traffic still shows CPU contention, compare the current four-vCPU allocation with a reversible six-vCPU trial using the same model, prompts, and server load. Measure generation latency, guest swap, host headroom, and Minecraft health. Consider a RAM increase if measurements show memory pressure or sustained swapping. Change one variable per comparison and use the owner's existing Proxmox access if a resize is approved. [CPU thread sweep](../benchmarks/qwen35-4b-thread-sweep.md)

## Deployment progress

On December 4, 2026, the owner explicitly approved the scoped setup. The rendered units passed syntax verification on Oracle with systemd 257, and the deployment bundle contained the verified bridge archive and existing trusted ED25519 host key. The owner created the Minecraft-side service identity and key and confirmed its route source address. The owner installed the restricted public identity on Oracle, checked the effective forwarding limits, and reloaded SSH. A fresh owner login verified the forwarding account and the original active loopback inference service.

The owner installed both unit files on Minecraft and started the tunnel. A health request through its Unix socket returned `{"status":"ok"}`. The owner created the instance-local AMP account, entered the password locally, and confirmed at least 4 GiB available on the Oracle host. The new account was enabled with no initial roles. After specific owner confirmation, the UI showed only the existing Oracle Pilot role granted. The owner is running the service-identity SSH restriction checks and the initial bridge start. Live public chat, reconnect verification, and enabling both units at boot remain pending.

The service identity authenticated with its dedicated key. Oracle rejected a shell session and denied forwarding to another port. The first bridge process then stopped during credential validation. An unprivileged transient unit reproduced the issue with a root-owned systemd credential file at mode 0440. An independent archive check found that the original zipapp entry point did not propagate the failure status. The revised reader accepts protected root-owned systemd credentials while keeping the original rules for ordinary credential files. The entry point now exits with the bridge's status, and diagnostics identify the failed configuration stage without printing the secret.

All 45 local tests passed. The corrected archive `build/oracle-minecraft-bridge-v2.pyz` passed integrity and exit-status checks. SHA-256 is `f6a6c60b81e3d451eacfe62928638a5c6d6b9af9d1f216ab0af3cd424d600d26`. The owner was given the updated installation and isolated credential check. Keep the initial archive as a rollback copy and verify readiness before sending the first in-game question.

The owner installed v2 and confirmed the systemd credential was readable as the service user. During startup, AMP returned a generic request rejection before the listening event. The owner was given a local password re-entry step and a transient probe that checks AMP login and console read separately. The source now reports whether disconnection happened during preparation, login, or an established session, and it stops on an explicit login rejection instead of retrying the same credential. The five focused bridge tests passed. This diagnostic improvement has not been deployed with v2.

The owner reported that the dedicated AMP account initially had no password and then completed the password form. The account still shows the intended instance-local role. The model's loopback health passed again. After the credential was entered locally, the transient probe passed AMP login and console read. The earlier rejection belonged to the stopped process. Systemd reported starting the bridge again, and the readiness event and first public reply remain pending. After verifying a public reply, test recovery from a tunnel restart and a bridge restart before enabling both units at boot.

The owner confirmed that Oracle replied in Minecraft through the running public bridge. Live recovery after restarting the tunnel and bridge, boot enablement, and independent confirmation of second-player visibility remain open for this deployment. The owner identified conversation continuity and awareness of in-game events as follow-on work. Scope those after the reliability checks, with separate decisions about which log events players can ask Oracle about and how long conversation context is retained.

The owner later reported that two players tested several questions successfully and confirmed that this session followed the controlled model tunnel restart. This verifies tunnel recovery in live use by owner report. Whether each client saw replies to the other player's questions remains unconfirmed. The remaining rollout steps are to verify a public reply after restarting the bridge itself and then enable both units at boot.

The owner reported successful `systemctl enable` output with a boot symlink for each unit. The follow-up checks reported both units `enabled` and `active`. The services run on the Minecraft VM and its tunnel goes directly to the Oracle VM. A full Minecraft VM reboot has not been tested.

The owner's screenshot for the bridge restart check shows a generated Spanish reply delivered in Minecraft and the corresponding public-mode service journal with a reply acknowledgment. The visible metrics show 0.29 s in queue, 4.92 s to the first model token, and 9.22 s of model backend time. This closes the bridge restart delivery check. The Spanish compass recipe test exposed an answer-quality gap. The delivered reply interpreted the recipe question as a request to craft an item and referred the player elsewhere. The reviewed offline reference covers crafting tables, zombie drops, and elytra. Carry the compass prompt and an English counterpart into the next quality check alongside those reviewed topics. The bridge stays on its current release.
