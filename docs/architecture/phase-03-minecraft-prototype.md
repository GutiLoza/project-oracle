# Phase 03 Minecraft chat prototype

*December 2, 2026*

## Local milestone

The adapter targets a vanilla Java dedicated server with a line-oriented console. Players type `Oracle, ¿dónde consigo élitras?`, `@Oracle what do zombies drop?`, or `Hey Oracle, tell me a joke about gravel` in ordinary chat. Oracle replies to the asking player as `[Oracle]` in the chat window. The original player message follows the server's existing chat behavior. The adapter recognizes a bounded username and the expected Java chat log envelope, then writes a literal, targeted `tellraw` command to the server's stdin. The actual server edition, version, chat format, command syntax, and launch setup still need confirmation. The console adapter is provisional until that check. [Minecraft Java dedicated server](https://www.minecraft.net/en-us/download/server)

- Routing recognizes the reviewed vanilla crafting-table, regular zombie drop, and elytra acquisition questions. It uses Spanish for Spanish, mixed, and unclear input and English for clear English. It uses the broader whole-question patterns where Phase 02 reviewed them. Unsupported mechanics, server-specific questions, and combined requests receive a reviewed uncertainty line immediately. The Phase 02 runners and the adapter share the reference module. [Routing](../../oracle_minecraft/routing.py) · [Reviewed reference](../../oracle_minecraft/reference.py)
- The inference client sends a fresh two-message request to the pinned CPU-only Qwen3.5-4B through a private Unix socket. Model use is limited to explicit jokes about Minecraft, gravel, creepers, fall damage, lava, or pickaxes. The request uses the retained v2 persona with a per-request language instruction, a 64-token completion cap, temperature 0.7, streaming, and prompt reuse disabled. It passes the selected topic and language. The adapter requires a complete stop and a short, plain line that passes a conservative language check. Model uncertainty, unsuitable replies and service errors use the reviewed fallback pool. [Inference client](../../oracle_minecraft/inference.py) · [Pinned llama.cpp HTTP documentation](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/server/README.md)
- Generation has one running request and one queued request globally, with at most one outstanding generation per player. A full queue returns a reviewed fallback immediately. Reviewed answers and known misses go straight to the player. A single bilingual waiting joke is eligible at three seconds from arrival while a check is running. A queued request must start work before a waiting joke can appear. The adapter starts the 17.5-second clock when it reads the player chat record. It cuts off work at 17.45 seconds, cancels its HTTP client, and reserves 50 ms to issue the reviewed timeout reply. It drops late results. The measurement stops at the console pipe write. Server-side scheduling and client rendering need a separate measurement. [Admission and timing](../../oracle_minecraft/engine.py)
- The adapter mirrors the existing server stdout and returns the Minecraft process's exit status. Its own diagnostics contain event categories, queue time, time to first model token, backend duration, cancellation request, and whether it handed the reply to the console pipe. The prototype is stateless and uses only the offline reference and the configured model socket. The adapter drops an immediate reply if the console pipe cannot accept a complete command. A stalled console or a lagging server can affect client delivery. [Console adapter](../../oracle_minecraft/__main__.py)

## Local validation

The workstation has Python 3.9.6 and curl 8.7.1 with Unix socket support. It has no usable Java runtime, so an executable Python fixture stands in for the Java process. The full path uses an actual curl subprocess and a mode-0600 Unix socket in a temporary owner-only directory. No TCP listener, homelab connection, package install, artifact download, or service change was part of the milestone.

```bash
ORACLE_TEST_TIMINGS=1 python3 -B -m unittest discover -s tests -v
python3 -B benchmarks/scripts/timed_minecraft_replies.py
for dataset in benchmarks/datasets/oracle-minecraft-{matching-v1,matching-challenge-v1,intent-challenge-v1,scoped-challenge-v1}.json; do
  python3 -B benchmarks/scripts/minecraft_matching_benchmark.py --include-intent "$dataset"
done
```

All six local tests passed. The full-path fixture recorded its first waiting joke at 3.001 seconds and the stalled request's timeout at 17.451 seconds, including 3.268 seconds in queue. The mock HTTP server observed the disconnect, and a subsequent Spanish generation completed. The 24 Phase 02 timed fixtures and the matching benchmark comparisons also passed. [Local tests](../../tests/test_minecraft_prototype.py) · [Phase 02 timed evidence](../benchmarks/oracle-timed-minecraft-replies.md)

The runtime replay of the 96 existing matching questions found 21 correct matches, 48 correct abstentions, 27 missed matches, and zero wrong matches against the fixture labels. Language selection differed from one historical mixed label whose actual question is written in English. These are regression results on existing synthetic cases. [Phase 02 matching evidence](../benchmarks/oracle-minecraft-matching.md)

## Approval for read-only discovery

The owner approved read-only discovery on December 2, 2026 and opened a Minecraft guest shell in the chat terminal. The destination matched a known host key. A fresh public-key-only attempt reached the SSH server and authentication was rejected before any remote commands ran. The terminal output is readable here. The owner can run the read-only checks in the open session and the output can be inspected here. Discovery covers the edition and version, service lifecycle, console format, and available runtime tools. Use the following checks on a systemd-managed Minecraft host after identifying its service unit. If the owner supplies deployment details directly, skip the corresponding remote checks.

```bash
ssh -T -S none \
  -o BatchMode=yes -o StrictHostKeyChecking=yes \
  -o PreferredAuthentications=publickey -o PasswordAuthentication=no \
  -o KbdInteractiveAuthentication=no \
  '<authorized-minecraft-alias>' 'bash -s' <<'ORACLE_DISCOVERY'
MC_UNIT='<minecraft-unit>'
systemctl show "$MC_UNIT" -p LoadState -p ActiveState -p SubState -p User -p KillMode -p TimeoutStopUSec
command -v python3 curl ssh
python3 --version
curl --version
ssh -V
ORACLE_DISCOVERY
```

Confirm the exact Minecraft version and one synthetic server-side chat log line with the owner. Confirm from the existing launch arrangement how the server gets stdin and stops, using a redacted launch description. Expected impact is one SSH connection and read-only local commands. An SSH login may be audited, and service metadata can identify the local deployment account, so keep it private. Verification is a fresh key-only login, an active and identified service, and recorded compatibility results. There is no deployment state to roll back. End the SSH session after discovery. [OpenSSH client options](https://man.openbsd.org/ssh.1)

The owner ran the first read-only probes in the open session. The guest has Python 3.14.4, curl 8.18.0, and Temurin OpenJDK 25.0.5. No Minecraft service appeared among the loaded units checked, and the session account had no running Java process at that moment. These checks leave open a stopped installation, a custom launcher, or a server running under another account. Minecraft edition and version, console format, and launch and shutdown behavior remain unverified.

A host-wide process check found Java running under the `amp` account, which suggests CubeCoders AMP manages the instance. The active server type and version still need confirmation in the AMP console. Review AMP's management of console input and shutdown before picking a pilot adapter. The raw console wrapper remains a local fixture and isolated-server candidate. The owner permits necessary updates, and the discovery results have established no update requirement. [CubeCoders Minecraft server configuration](https://discourse.cubecoders.com/t/minecraft-java-edition-server-configuration-guide/5648)

The owner confirmed AMP is configured for the Official (Vanilla) server type and Minecraft Java Edition 1.21.2. Typing the synthetic text into the AMP console produced an unknown-command error. This exercised the console command input. The parser compatibility check requires the console output from the same text sent through in-game player chat. The current discovery does not require an update. [Minecraft Java Edition 1.21.2](https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-2)

The owner provided client and AMP console screenshots of both capitalizations of the synthetic address. AMP displays timestamps and groups the chat text under the player name. This confirms player chat reaches AMP on the current server. The screenshot shows the rendered console. The raw Java stdout format and AMP event payload remain unverified. Local replay of both addresses through the raw Java fixture selects the reviewed Spanish fallback. Private details from the screenshots stay out of repository records.

For an AMP-managed pilot, evaluate the instance's documented API for structured player chat and targeted replies. CubeCoders documents inspecting the instance's `/API` and demonstrates console delivery through `Core.SendConsoleMessage`. Check the installed build's console update method and permissions live before implementing a transport. The reply method can execute arbitrary console commands, so a pilot must establish whether access can be narrowly scoped to this instance and whether the adapter can emit only a validated, literal `tellraw`. Reject stale or replayed chat and measure intake delay against the same 17.5-second budget. Live API credentials, role changes, and sending console commands require owner review before activation. [CubeCoders AMP API client](https://github.com/CubeCoders/ampapi-node) · [CubeCoders console update endpoint discussion](https://github.com/CubeCoders/AMP/issues/1173)

The signed-in local API browser identifies AMP 2.8.0.10 Mainline, built October 28, 2026. The installed documentation confirms that `POST /API/Core/GetUpdates` takes an empty JSON object and returns a session-relative delta that includes console output. The method lists no extra permission and the API requires an authenticated session. `POST /API/Core/SendConsoleMessage` takes a required `message` string and requires `Core.AppManagement.SendConsoleInput`. The ADS documentation lists `ManageInstance` with a required instance ID. Only the documentation was inspected. The Minecraft instance's authenticated route, a sanitized synthetic event payload, and the narrowest workable permission scope remain open. Console input remains a general administrative capability even if Oracle code emits only a validated `tellraw`.

## Tentative pilot for separate approval

Launch the adapter under the Minecraft service identity around the existing Java launch command. The expected entry point is `python3 -B -m oracle_minecraft --inference-socket '<private-directory>/model.sock' -- <existing-java-command-and-arguments>`. Preserve the server working directory and existing Java settings. Confirm that the supervision layer allows the adapter to issue `stop`, wait for the regular Minecraft world save, and propagate the JVM exit status. Test this on an isolated server before proposing changes to the live launch arrangement. The console wrapper would become responsible for piping player chat and operator commands, which makes the shutdown and rollback drills part of the pilot.

The candidate transport is an owner-approved public-key SSH local stream forwarding from the Minecraft host to the Oracle guest's existing `127.0.0.1:8080`. It needs a server-side authorization decision, with a restricted identity or an existing mechanism the owner approves for that destination. The private directory and socket must be owned by the Minecraft service identity. A foreground pilot connection would use the command below with the approved alias and a new short socket path. It requires a separate approval for the forward and any account, key, network, or service changes. [OpenSSH local forwarding](https://man.openbsd.org/ssh.1#L) · [OpenSSH socket permissions](https://man.openbsd.org/ssh_config.5#StreamLocalBindMask)

```bash
ssh -NT -S none -o BatchMode=yes -o StrictHostKeyChecking=yes \
  -o PreferredAuthentications=publickey -o PasswordAuthentication=no \
  -o KbdInteractiveAuthentication=no -o ForwardAgent=no \
  -o ExitOnForwardFailure=yes -o StreamLocalBindMask=0177 \
  -L '<private-directory>/model.sock:127.0.0.1:8080' '<authorized-oracle-alias>'
```

The raw inference endpoint stays on IPv4 loopback inside the Oracle guest. The client has no TCP fallback. The wrapper depends on a vanilla-format console, UTF-8 output, a responsive logging sink, and a mod-free client for the compatibility check. Treat servers with customized chat, console middleware, Bedrock, or a managed panel as unverified. Review the scope of anybody with shell access as the Minecraft service identity before forwarding the raw model API. For rollback of an approved pilot, stop the adapter with the normal graceful server shutdown, close the foreground tunnel, restore the original launch arrangement, and verify vanilla join, chat, and world state. Exact activation and rollback steps depend on discovery and require approval before execution.

## Open quality and reliability checks

- Run an isolated Java and vanilla-client smoke on the confirmed version. Check direct address syntax, private receipt of the reply, default Spanish, English, mixed messages, no response to ordinary mentions, and continued normal chat. Measure from client submission to client display. Confirm console handling of signed chat, operator input, disconnects, and graceful stop. A compatible fixture is weaker evidence than the real server.
- Use fresh bilingual paraphrases and lookalikes to measure recognition and wrong matches. Review model humor, factual restraint, brevity and language with an owner-scored set. The Spanish 2B/4B pilot and the SmolLM3/4B blind review remain unscored. The full 100-prompt Oracle-Bench run and candidate review, including the pending Qwen3.5-0.8B comparison, stay open. [Oracle-Bench protocol](../benchmarks/oracle-bench-v1.md)
- During an approved integration test, measure the single slot under a two-player overlap and a bounded burst representative of up to 14 players. Separate queue time, warm streaming, console time, and client-visible latency. Record timeout and cancellation evidence, confirm a follow-up immediately after a real disconnect, and capture model read failures before and during the first token. Phase 02 verified short loopback trials and one automatic restart. Repeat recovery with chat in flight, test tunnel loss and restoration, and cover reboot and repeated failures as distinct approved cases. Record host and guest counters and stop if host available memory falls below 4 GiB, sustained new swapping develops, or production health deteriorates. [Loopback tests](../benchmarks/oracle-loopback-reliability.md) · [Restart recovery](../benchmarks/oracle-restart-recovery.md)

On December 3, 2026, the signed-in AMP dashboard showed the Minecraft instance offline and offered a Start control. The read-only check stopped at that point. The instance route and synthetic event payload remain unverified.

The owner approved AMP and Minecraft instance operations. The Minecraft tile's Start Instance action brought the AMP instance online with the application idle. The instance's Start action brought the game to Running. The Minecraft Console opened through a same-origin AMP instance proxy. The game was left running for the chat check. No update, role change, or console command was applied. If rollback is needed, use AMP's normal graceful shutdown and verify that the instance reports offline.

The live read-only check used Brave's Network inspector on the signed-in Minecraft instance. The panel used the ADS instance proxy for `GetUpdates` and a separate WebSocket for live instance updates. Two frames matched the synthetic `Oracle, prueba` text. In each, the outer `Message` was `ConsoleEntry` and `Id` was present. The nested `Parameters` included `Type: Chat`, `Source` containing a Java username, `SourceId`, `Contents` containing the exact test text, and `Timestamp` in the JSON date string format `/Date(<epoch-ms>)/`. The check recorded only field names and synthetic content. The event schema is verified for this AMP build. Timestamp skew, repeat or reconnect behavior, and receipt-to-client latency remain unmeasured.

## Local AMP adapter

The adapter accepts frames in the observed AMP format from a caller that owns the instance connection. It checks the envelope and chat type, validates the Java username, and routes explicit mentions through the existing Oracle engine. It hands the publisher a single literal, player-targeted `tellraw` payload and an absolute monotonic deadline. The vanilla console wrapper and AMP adapter share the command formatter. [AMP adapter](../../oracle_minecraft/amp.py) · [Command formatter](../../oracle_minecraft/chat.py)

The adapter converts the AMP event timestamp to an elapsed duration at receipt, then uses the monotonic clock for the remaining 17.5-second budget. It drops pre-start, expired, and future-dated events. It suppresses repeats with a bounded in-memory digest of the username, timestamp, and text, expiring each entry when its reply would be due. AMP's event ID remains outside that decision until its behavior across reconnects is measured. Clock skew between AMP and the adapter can reject otherwise valid events, so the live pilot needs a clock check. Event digests expire without leaving player or dialogue records on disk.

Run `python3 -B -m unittest discover -s tests -p test_amp_adapter.py -v` for the AMP adapter cases. They replay synthetic versions of the observed frame and cover bilingual reference and fallback payloads, malformed and non-chat events, invalid reply targets, replay suppression, stale or future events, and cancellation after simulated intake delay. The full suite uses `python3 -B -m unittest discover -s tests -v` and includes the existing fake Java and Unix-socket test. The AMP publisher in these tests is a local fixture. [Test fixture](../../tests/test_amp_adapter.py)

## Foreground AMP pilot

The local pilot client implements AMP login, console delta polling, one targeted console reply, and logout. It supports a direct instance endpoint and the observed ADS proxy. It reads the service login token at a hidden terminal prompt. Credentials and session IDs stay out of arguments, logs, and tracked files. The client accepts HTTPS or HTTP to a numeric loopback address. All 16 tests passed with `python3 -B -m unittest discover -s tests -v`, including six new pilot tests. They cover both address modes, mock token login, discarding initial history, one targeted send, denial without retry, expiry before a send, and logout. The installed instance's response to a service login and the actual console reply remain unverified. [Pilot client](../../oracle_minecraft/amp_pilot.py) · [Mock AMP tests](../../tests/test_amp_pilot.py) · [CubeCoders SDK](https://github.com/CubeCoders/ampapi-node/blob/master/ampapi.js) · [CubeCoders ADS proxy example](https://discourse.cubecoders.com/t/webhook-and-stream-deck-integrations/34321)

**Proposed access for owner confirmation.** Create a temporary `oracle-pilot` account and `Oracle Pilot` role in the Minecraft instance only. Start with the minimum permissions needed to authenticate to that instance and read its console deltas. After the read-only probe passes, allow only `Core.AppManagement.SendConsoleInput` there for one reply. Keep ADS-wide, other-instance, lifecycle, configuration, and file permissions outside the role. The owner handles the token locally. The live permission itself can send general console commands. The pilot limits its own behavior to one prewritten `tellraw` addressed to the selected consenting player. [AMP instance-level roles](https://discourse.cubecoders.com/t/managing-user-permissions-in-amp/2301)

The owner approved the Minecraft-only scope. The browser reached Role Management within the Minecraft instance. Automatic approval review rejected the proposed role creation because it assessed the role record as visible across all AMP instances and therefore outside that scope. The form was canceled and the role list showed no `Oracle Pilot` entry. No account, role, token, or console permission was created. A globally visible role with permissions confined to Minecraft is a separate scope decision. Verify its actual permissions before any account uses it.

The owner subsequently approved AMP-wide visibility with grants limited to Minecraft. The role created through the Minecraft instance editor was actually labeled Instance Specific by the installed AMP build. Its only checked grant was `Core.AppManagement.ReadConsole`. The owner created `oracle-pilot` in the Minecraft instance. The account's membership was verified as `Oracle Pilot` only. Console input has not been granted.

**Implementation and impact.** Use a private temporary checkout copy on the Minecraft guest and its existing Python and curl. Prefer the existing loopback endpoint of the Minecraft AMP instance after confirming its port and that it accepts instance-local authentication. The in-app management route is currently available and the game reports Sleeping. The player can join through the normal game entry point when the probe is armed. The automated guest SSH attempt previously rejected key-only authentication, so staging and execution need the owner's existing shell route or a separately approved way to stage files. No service install, model load, restart, or listener change is part of the pilot.

```bash
python3 -B -m oracle_minecraft.amp_pilot \
  --amp-url 'http://127.0.0.1:<instance-port>' --direct-instance \
  --username oracle-pilot

python3 -B -m oracle_minecraft.amp_pilot \
  --amp-url 'http://127.0.0.1:<instance-port>' --direct-instance \
  --username oracle-pilot --reply-player '<consenting-player>'
```

**Verification and rollback.** Check access is limited to the Minecraft instance, measure event age in observe mode with `Oracle, prueba`, and confirm AMP clock alignment before the send. Then ask the chosen player to send `Oracle, ¿dónde consigo élitras?` and confirm one private reply before 17.5 seconds. The pilot polls for up to 90 seconds and exits after one probe or one reply attempt. It does not retry a send. An API acknowledgment alone does not establish client receipt. End the pilot with Ctrl-C if necessary, revoke its service login token, disable the temporary role or account, and verify that the pilot can no longer authenticate or send. Start a new conversation at the next phase or for an unrelated major topic.

**Password-based read-only launch.** The CLI also accepts `--password` and prompts with hidden input. Direct-instance password authentication passed against the mock AMP server and the full 16-test suite passed. The local ignored `build/oracle-amp-pilot.pyz` archive contains the pilot code only. It passed a packaged CLI smoke check. Its SHA-256 is `2266956c75eecd5ce6e4a0141f13a0e8950ac73dca5c50a14611ba1f23c707c7`. The controller address available in the Mac browser uses plain HTTP. Discover the Minecraft instance's existing web port through the owner's authorized shell and stage the archive privately on the guest for a loopback test. AMP's network-settings screen exposed game and SFTP ports but did not show the instance web port. Confirm the web endpoint with the read-only instance-manager command. [AMP Instance Manager reference](https://discourse.cubecoders.com/t/amp-instance-manager-command-line-reference/2249)

The owner ran the instance-manager check. It confirmed that the vanilla Minecraft AMP instance runs directly on the guest and has a separate IPv4 loopback web endpoint. The read-only live probe can use that endpoint from the guest. Archive staging and the live authentication and console checks are still pending confirmation.

The owner staged the archive and ran the live observer from the Minecraft guest. `oracle-pilot` authenticated at the instance's loopback endpoint and completed the first `GetUpdates` request with the expected console list. The first observation window elapsed without a qualifying probe. A second run reached `amp_listening`. A matching live event and any client-visible reply remain pending.

The owner sent the probe from Minecraft. The live console showed three copies, and an instance-scoped `GetUpdates` response included matching player chat. The captured HTTP response used ISO UTC timestamps with seven fractional digits, whereas the WebSocket used JSON epoch-millisecond dates. The initial parser handled only the WebSocket format, discarding the HTTP entries before they reached routing. The shared parser now accepts both observed formats and retains their UTC millisecond timestamp. The mock polling test uses the observed HTTP format. The replacement archive `build/oracle-amp-pilot-v2.pyz` passed its CLI smoke check. Its SHA-256 is `25143232b651f70b4bd23b7015f3cc40e82b28de54d150b2ade45f1c702b48c9`. The next live check is a fresh read-only probe with that archive. No role or AMP settings were changed during diagnosis.

The v2 archive passed the live read-only check. The temporary pilot account authenticated at the Minecraft instance loopback endpoint and reported `amp_probe_seen` with an event age of 0.47 seconds. This measures AMP's event timestamp to receipt by the pilot. A client-visible reply is the next measurement.

The owner confirmed readiness for the one-reply test. The instance-specific `Oracle Pilot` role was verified with exactly `ReadConsole` and the temporary `SendConsoleInput` grant. The owner was given the v2 foreground command with `--reply-player` and the exact reviewed elytra question. Remove the console-input grant after the run and verify that the role returns to read-only.

The first reply attempt used Oracle's name as the target instead of the asking player's Java username, so the foreground player filter did not admit the chat event. The corrected run used the actual asking player as the target. The owner confirmed seeing the private in-game reply. No terminal timing for the corrected reply was supplied, so the end-to-end client latency remains unmeasured. The console-input grant was removed immediately afterward. AMP showed `SendConsoleInput` inactive and `ReadConsole` as the role's only grant. The existing pilot account remains read-only.

## One model-backed AMP request

The foreground pilot accepts an optional `--inference-socket` with one selected Java player. It accepts exactly `Oracle, contame un chiste sobre grava` in this mode and exits after that request. It passes the language and topic to the existing Qwen3.5-4B client. It may send one waiting line after three seconds and one final generation or reviewed fallback. Intake and backend time share the 17.5-second deadline. The AMP adapter reserves 0.5 seconds for delivery over its local HTTP connection. This is a pilot setting awaiting live measurement. AMP acknowledgment time is recorded separately from the player's receipt. A console send is never retried. Existing observe and reviewed-reply modes remain available. [Pilot client](../../oracle_minecraft/amp_pilot.py) · [Inference client](../../oracle_minecraft/inference.py)

The local regression suite ran 19 tests using Python 3.9.6 and curl 8.7.1. A mock AMP HTTP server and a mode-0600 Unix socket streaming server verified one Spanish waiting line followed by one private model reply. A separate case verified the reviewed uncertainty line on model transport failure. The deadline test charges 16.75 seconds of synthetic AMP intake before cancellation. Run `python3 -B -m unittest discover -s tests -v` to reproduce. The ignored `build/oracle-amp-model-pilot.pyz` includes the retained persona and passed a packaged entry point and persona verification. Its SHA-256 is `6db35c3364a18f861cb742b8f484e0e10c62346887b3501cf0c90ceb37233ba1`. [Pilot tests](../../tests/test_amp_pilot.py) · [AMP intake tests](../../tests/test_amp_adapter.py)

**Proposed live test for separate approval.** From the Minecraft VM, use the owner's existing approved public-key-only SSH route to the Oracle guest to create one temporary local Unix socket to the existing inference port. A fresh key-only connection, a known host key, and an owner-confirmed Oracle transport are prerequisites. Confirm that the existing inference service is healthy and bound to loopback, the host has at least 4 GiB available, and the service remains responsive. Use the same unprivileged Minecraft VM account for the socket and the foreground pilot. Stage the reviewed archive privately. Temporarily grant console input to the existing Minecraft pilot role for one run. The account stays instance-scoped. The AMP permission allows general commands and is removed after the test. There is no listener on the LAN, package installation, persistent service, or model configuration change in this proposal. [OpenSSH forwarding](https://man.openbsd.org/ssh.1#L) · [OpenSSH socket mode](https://man.openbsd.org/ssh_config.5#StreamLocalBindMask)

```bash
# In one Minecraft guest shell, create a fresh private directory and keep SSH in the foreground.
umask 077
mkdir -m 700 '<new-private-pilot-directory>'
ssh -NT -S none -o BatchMode=yes -o StrictHostKeyChecking=yes \
  -o PreferredAuthentications=publickey -o PasswordAuthentication=no \
  -o KbdInteractiveAuthentication=no -o ForwardAgent=no \
  -o ExitOnForwardFailure=yes -o StreamLocalBindMask=0177 \
  -L '<new-private-pilot-directory>/model.sock:127.0.0.1:8080' '<authorized-oracle-alias>'

# In a second shell as the same owner-approved Minecraft guest account.
python3 -B ./oracle-amp-model-pilot.pyz \
  --amp-url 'http://127.0.0.1:<instance-web-port>' --direct-instance \
  --username oracle-pilot --password --reply-player '<consenting-player>' \
  --inference-socket '<new-private-pilot-directory>/model.sock'
```

Have the selected player send the exact joke request after the pilot reports `amp_listening`. Verify one generation or reviewed fallback, whether a waiting line appeared, and the time to final receipt in the vanilla client. Record AMP acknowledgment, inference timing, and host and guest counters. Stop if service health degrades, host available memory drops below 4 GiB, or sustained new swapping develops. For rollback, end the foreground pilot and SSH with Ctrl-C, verify the SSH socket is closed, remove the temporary AMP console-input grant, and verify the role is read-only and the original inference service remains healthy. Use placeholders for all private routes. Start a new conversation at the next phase or for an unrelated major topic.

The owner approved the temporary forward and one model-backed reply. A fresh public-key-only connection from the Mac through the existing authorized Oracle route verified that the inference unit is active, its only listener on the inference port is IPv4 loopback, and its health response is `ok`. The guest reported 5,659,864 KiB available. This was a read-only check without a model request. Host memory is separate and has not been measured for the pilot. The approved forward originates on the Minecraft VM. An authorized public-key route from that VM to Oracle has not been identified, so the forward and console-input grant were left off.

The owner tried the public-key-only check from Minecraft. SSH stopped at host verification, before user authentication. A fresh Mac connection restricted to ED25519 verified the Oracle host key already trusted on the Mac. A retry can pin that verified public host key in a temporary known-hosts file on Minecraft. Neither guest's SSH configuration needs to change for this diagnostic.

The owner retried from Minecraft with the verified public host key. The connection reached user authentication and Oracle rejected the available identity. The guest-to-guest forward is blocked without a separately authorized credential. No key or SSH configuration change was made.

### Alternative one-shot connection from the Mac

**For separate approval.** Run the same one-request pilot on the owner's Mac. Use the existing owner-authorized SSH login to each guest and forward the two loopback HTTP endpoints to separate private Unix sockets on the Mac. This leaves the inference service and AMP instance listening locally on their respective guests. It requires no key copy, agent forwarding, guest firewall change, or new TCP listener. The Mac is required for the attended pilot. A persistent deployment would need a separate path. A process running as the Mac owner could access either socket while the respective tunnel is open, so use a fresh owner-only directory, keep both SSH sessions in the foreground, and close them after the test. The console-input grant remains limited to the Minecraft pilot role and the approved test window. [OpenSSH local forwarding](https://man.openbsd.org/ssh.1#L) · [OpenSSH socket permissions](https://man.openbsd.org/ssh_config.5#StreamLocalBindMask)

The archive `build/oracle-amp-model-pilot-v2.pyz` adds `--amp-socket`. The AMP and model clients both check the socket and its directory ownership and permissions. A failed socket validation cannot fall back to TCP. The complete mocked pilot exercises both Unix sockets. The archive SHA-256 is `3f804e8ec095249084b27626edf0dfb3ad5f2a02a35a640fe50d2ff8f0343bd9`.

```bash
# On the Mac, print and reuse this private directory in each terminal.
oracle_pilot_dir=$(mktemp -d /tmp/oracle-pilot.XXXXXX)
printf '%s\n' "$oracle_pilot_dir"

# Temporary AMP forward using the owner's usual authorized Minecraft SSH login.
ssh -NT -S none -o StrictHostKeyChecking=yes -o UpdateHostKeys=no \
  -o ForwardAgent=no -o ExitOnForwardFailure=yes -o StreamLocalBindMask=0177 \
  -L "$oracle_pilot_dir/amp.sock:127.0.0.1:<instance-web-port>" '<authorized-minecraft-ssh>'

# Temporary model forward in a separate Mac terminal, with the same directory.
ssh -NT -S none -o StrictHostKeyChecking=yes -o UpdateHostKeys=no \
  -o IdentitiesOnly=yes -o BatchMode=yes -o PreferredAuthentications=publickey \
  -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no \
  -o ForwardAgent=no -o ExitOnForwardFailure=yes -o StreamLocalBindMask=0177 \
  -i '<existing-authorized-identity-path>' \
  -L "$oracle_pilot_dir/model.sock:127.0.0.1:8080" '<authorized-oracle-ssh>'

# From a third Mac terminal, verify both endpoints before requesting console input.
curl --fail --silent --max-time 3 --unix-socket "$oracle_pilot_dir/amp.sock" \
  --output /dev/null --write-out '%{http_code}\n' 'http://127.0.0.1:<instance-web-port>/API'
curl --fail --silent --max-time 3 --unix-socket "$oracle_pilot_dir/model.sock" http://127.0.0.1:8080/health

python3 -B build/oracle-amp-model-pilot-v2.pyz \
  --amp-url 'http://127.0.0.1:<instance-web-port>' --amp-socket "$oracle_pilot_dir/amp.sock" \
  --direct-instance --username oracle-pilot --password --reply-player '<consenting-player>' \
  --inference-socket "$oracle_pilot_dir/model.sock"
```

Verify a single private reply at the client as in the original proposal. Rollback is Ctrl-C in both foreground SSH sessions, confirmation that the sockets no longer connect, removal of temporary console input, and verification that AMP is back to read-only and inference is healthy.

The owner approved the Mac alternative. The authorized Mac public-key login established the inference forward. The Minecraft VM rejected the key-only AMP-forward attempt, so the owner established that forward using the usual interactive SSH login from the Mac. Both sockets were verified as mode 0600 in a mode-0700 directory. The AMP API page returned HTTP 200 through its socket and the model health response was `ok` through the other. The AMP role remained read-only while waiting for the live test window and the owner's host-memory check.

## Successful corrected live model pilot

On December 3, 2026, the corrected v3 archive accepted one selected player's in-game request for the Spanish gravel joke using the two approved Mac Unix-socket forwards. The CPU-only Qwen3.5-4B streamed a reply that passed the local checks for language, length and format. AMP acknowledged one waiting line and one generated private reply. The owner confirmed the test action. Independent client-render time and human scoring of the joke were not captured.

| Event | Seconds |
| --- | ---: |
| AMP timestamp to backend start | 0.553 |
| Waiting line acknowledged by AMP | 3.170 |
| Backend start to first token | 4.212 |
| Backend start to completed stream | 6.633 |
| Final generated reply acknowledged by AMP | 7.348 |

The final acknowledgment was within the 17.5-second budget. After the pilot, AMP showed only `ReadConsole` on the instance-specific role, both temporary SSH forwards and socket files were closed, and the existing inference unit was active on IPv4 loopback with health `ok`. The guest reported 5,680,608 KiB available after teardown. The next milestone is a separately reviewed reliability run for client-visible timing and repeatability. This result covers one generated request in the attended test, with no persistent Oracle connection to AMP.

The owner confirmed readiness and host headroom. One listening window elapsed without a matching event and issued no model request. The retry admitted one request. AMP acknowledged the waiting line at 3.078 seconds from the event and the reviewed uncertainty line at 4.669 seconds. The owner confirmed seeing both lines in Minecraft. The inference client discarded the stream before recording its first token, reporting the combined unexpected-model-or-backend error. A subsequent read-only model listing showed the full configured GGUF path as the model ID. The pilot had used and accepted only the bare filename. This is a verified identifier mismatch. The actual stream was not retained, so the original combined error does not distinguish that mismatch from an error frame.

The adapter now requests the configured model path and accepts exactly that path or the bare pinned filename. It logs a distinct category for a server error frame and for an unexpected model ID. Local regression coverage exercises the deployed path in the complete AMP mock and rejects another path with the same filename. All 21 local tests passed. The replacement archive is `build/oracle-amp-model-pilot-v3.pyz`, SHA-256 `5a5259f625d80af4c783ccebd998c63a0244b853413a278b3fa63640aa3a9ecf`. The one live request was consumed. The console-input grant was removed, AMP was verified read-only, and both SSH sockets were closed. A fresh read-only Oracle check confirmed that the original inference service remained active and loopback-bound. Successful live generation and client-visible latency remain pending another approved test.

```bash
sudo -H -u amp ampinstmgr ShowInstanceInfo <instance-name>
python3 -B ./oracle-amp-pilot.pyz \
  --amp-url 'http://127.0.0.1:<instance-web-port>' --direct-instance \
  --username oracle-pilot --password
```

## Client receipt and repeatability

The owner’s vanilla Java client log contains the completed model pilot from December 3. On the client's own clock it logged the synthetic question, the waiting line 3 seconds later, and the final reply 7 seconds later. Java records this log at one-second resolution, so the final interval is approximately 6–8 seconds including timestamp quantization. This measures client chat logging from the player's echoed question, with keyboard submission and visual rendering outside the measurement. AMP independently acknowledged the final command 7.348 seconds after its event timestamp. The failed model pilot also appears in the client log with a waiting line and the reviewed fallback. An overlapping pair was excluded. The workspace records only classifications and derived timing. [Client timing script](../../benchmarks/scripts/minecraft_client_timing.py) · [Focused tests](../../tests/test_minecraft_client_timing.py)

```bash
python3 -B benchmarks/scripts/minecraft_client_timing.py \
  "$HOME/Library/Application Support/minecraft/logs/latest.log"
```

**Proposed next live run.** Repeat the known Spanish gravel prompt three times in series with the same consenting player, v3 archive, two private Mac forwards, and existing role. Use a fresh invocation of the documented foreground pilot for each request and send only once after each `amp_listening` cue. Make no AMP or Oracle configuration changes. Before the window, check the Oracle host has at least 4 GiB available and verify both endpoints. Allow the existing temporary console-input permission only during this three-request run. For each request record classification, client log intervals, and AMP acknowledgments, and verify that at most one waiting line is logged. A client interval of 16 seconds or less is within budget at this resolution. Intervals of 17 or 18 seconds require finer observation. An API acknowledgment alone is insufficient. Count fallbacks and missing responses in the results. Three serial requests can establish a small repeatability sample. Capacity, restart recovery, and tails remain open.

This proposal may consume up to three generations on the CPU service and deliver up to three private final messages and three interim notices to the designated player. End earlier if a failure needs investigation, host headroom falls below the agreed floor, or service health deteriorates. On completion or abort, restore the Minecraft role to read-only, close both foreground forwards, verify that no pilot sockets are listening, and recheck the original model service. A new chat can start at the next phase or for an unrelated major topic.

## Three-request live repeatability result

On December 3, 2026, the owner approved and completed three sequential requests from a single vanilla Minecraft client, with the agreed host headroom confirmed before the run. The v3 archive and the same two foreground Mac forwards were used without changing model settings. Each admitted request generated one Spanish reply and one interim line. All three client-log pairs were unambiguous, and there were no fallbacks or timeouts.

| Run | Client waiting line (s) | Client final reply (s) | AMP final acknowledgment (s) | AMP event to backend start (s) | Backend time to first token (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 3 | 8 | 7.441 | 0.412 | 4.079 |
| 2 | 3 | 7 | 7.697 | 0.109 | 4.131 |
| 3 | 3 | 7 | 7.628 | 0.073 | 4.182 |

Client intervals run from the echoed question to local chat logging, with one-second timestamp resolution. AMP timing starts at the AMP event timestamp. The sample verifies repeatability for one Spanish prompt under sequential traffic, with no estimate of tail latency, capacity, or humor quality.

The console-input grant was removed and AMP reported only `ReadConsole`. Both SSH forwards and the temporary socket directory were closed. The original inference service remained active, IPv4-loopback-only and healthy. Post-run guest available memory was 5,681,508 KiB. The next reliability question is what two overlapping requests do to client-visible timing, queue wait, and cancellation. That requires a separately scoped run. Start a new conversation at the next phase or for an unrelated major topic.

## Two-player overlap pilot

The local overlap mode extends the foreground pilot with `--overlap-player`. It admits one copy of the approved Spanish gravel request from each of two distinct players, with a two-second admission window after the first request and a maximum two-second gap between their AMP timestamps. It reuses the one-slot engine and counts queue wait against each player's original deadline. A bounded publisher sends replies to their individual Java usernames. Logs use admission-order numbers instead of names. A late or absent second request leaves the pair incomplete. [Pilot code](../../oracle_minecraft/amp_pilot.py) · [Overlap test](../../tests/test_amp_pilot.py)

The local paired test used synthetic AMP events. It observed one model request at a time, a positive queue wait on the second, and two replies to their intended recipients. The client timing script now accepts `--player '<local-player>'` so another player's public chat echo does not make the local private reply ambiguous. Each client log measures its own receipt interval. [Client timing script](../../benchmarks/scripts/minecraft_client_timing.py)

**Proposed live run for approval.** Reuse the two private Mac forwards and the existing Minecraft-only role for one pair of consenting players. Check the original endpoints and confirm Oracle host headroom before enabling temporary console input. Use the following foreground command with both approved usernames. After the listing cue, each player sends `Oracle, contame un chiste sobre grava` once, close together. Run the per-player timing script on each client's log when available. Log the actual admission gap, each queue wait, timeout or cancellation evidence if it occurs, AMP acknowledgments, and receipt intervals separately. A run with a missing, late, or already completed first request does not establish overlap. The live pilot can generate at most two model replies and one interim line per player. The foreground process stops after the pair or an incomplete attempt. Remove the console grant, close both forwards, and verify inference health and read-only AMP permissions afterward. [Previously verified Mac forwards](#alternative-one-shot-connection-from-the-mac)

```bash
python3 -B build/oracle-amp-overlap-pilot.pyz \
  --amp-url 'http://127.0.0.1:<instance-web-port>' --amp-socket "$oracle_pilot_dir/amp.sock" \
  --direct-instance --username oracle-pilot --password \
  --reply-player '<first-consenting-player>' --overlap-player '<second-consenting-player>' \
  --inference-socket "$oracle_pilot_dir/model.sock"
```

The ignored pilot archive passed its CLI smoke check. SHA-256 is `7317121463c25e27f19a6ae74198e03cd4e2eaa4a66611b98343ab87442aa285`. No live settings or permissions were changed in this milestone. Start a new conversation at the next phase or for an unrelated major topic.

### First live overlap attempt

On December 3, 2026, both vanilla players sent the exact synthetic prompt. The owner's client logged the public echoes 10 seconds apart at one-second resolution. The pilot admitted the first request and canceled it when the two-second admission window expired. It logged 0.502 seconds before backend start and 2.004 seconds at the backend before cancellation, with no first token or private reply acknowledged. The owner's client log contained no Oracle reply during the attempt. This exercised cancellation on an incomplete pair. Queue behavior and private delivery under overlap are still open.

AMP returned to its instance-specific read-only role with only `ReadConsole` granted. Both ephemeral SSH forwards were closed and the temporary socket directory was removed. The inference service remained active on `127.0.0.1:8080` and returned health `ok`. Guest available memory after the attempt was 5,780,704 KiB.

Retry one pair in a fresh approved window. Have both players paste the prompt in advance and press Enter on the same voice count. Keep the two-second window for this retry so the second request arrives during the first generation. Continue to track receipt on each client, queue wait, and the final deadline separately.

### Live overlap retry

On December 3, 2026, the owner authorized a second one-pair attempt using the same archive and temporary forwards. The owner had confirmed host headroom for the preceding attempt a few minutes earlier. Both endpoints passed their checks. The pilot admitted one event, reported 0.040 seconds to backend start, and closed the incomplete pair after 2.002 seconds at the backend, before a first token. The owner's client captured four copies of the test prompt from one participant during setup and the test, then one from the second participant 20 seconds after the last of the four. The client captured no Oracle reply. This attempt left the two-player queue and delivery measurements open.

The console-input grant was removed, AMP displayed only `ReadConsole`, both forwards were closed, and the temporary sockets were removed. The inference service was still active on IPv4 loopback and reported health `ok`. For any subsequent live attempt, have both players confirm the prompt is already in their chat box before beginning one shared countdown. Send once per player. The two-second condition remains part of the test.

### Third live overlap attempt

Both participants pre-pasted the prompt and the owner confirmed host headroom. The same verified archive captured the first of the two requests. The owner's client logged the latest exact prompt from each participant three seconds apart at one-second resolution. The pilot canceled the incomplete pair after 2.004 seconds at the backend, with 0.508 seconds to backend start and no first token. AMP acknowledged no reply, and the owner's client logged none. The two-player queue measurement remains open.

AMP access returned to `ReadConsole` only. Both forwards and temporary sockets were removed. Inference remained active, IPv4-loopback-only, and healthy. Before repeating the live attempt, revise the local pilot to accept the second request while the first is still generating and use measured queue wait as the evidence of overlap. Preserve each request's 17.5-second deadline and verify the timing locally before another approved live run.

### Standing AMP permission for future tests

On December 3, 2026, the owner approved keeping console input enabled between tests. In AMP, **Minecraft → Configuration → Role Management → Oracle Pilot**, the instance-specific role now explicitly grants `Core.AppManagement.SendConsoleInput`. The role view confirmed exactly that grant and `Core.AppManagement.ReadConsole`. AMP allows general Minecraft console commands under this permission. To revoke it, return **Send Console Input** to inherited and verify that the role lists only `ReadConsole`. The approval covers this role setting. Each live test still needs a listening pilot and its own test window.

### Successful live overlap test

On December 3, 2026, both synthetic requests were admitted with AMP timestamps 1.073 seconds apart. The existing CPU inference service handled the pair through one slot. Both requests produced a generated Spanish reply and one interim line each. The second request reached the backend 5.185 seconds after its event timestamp, including AMP event and in-process queue time. Its interim line was sent when its backend check began. AMP acknowledged both final private commands within each player's 17.5-second deadline.

| Admission order | Event to backend start (s) | AMP interim acknowledgment (s) | AMP final acknowledgment (s) | Client interim and final (s) |
| --- | ---: | ---: | ---: | --- |
| First | 0.221 | 3.053 | 6.309 | 3 and 7 |
| Second | 5.185 | 5.271 | 11.610 | Final receipt confirmed by owner; timing unavailable |

The first player's vanilla Java log recorded one interim line and one final reply at one-second resolution. The owner subsequently confirmed that both players received their replies. The second player's client timing is unavailable. This sample verifies delivery under two-player overlap and leaves tail latency, live overload and timeout behavior, Minecraft adapter recovery, and human response-quality review open.

Both temporary forwards and sockets were removed. The existing inference service remained active, IPv4-loopback-only, and healthy, with 5,663,776 KiB available in the guest afterward. AMP console input remained enabled under the standing approval above.

### Next milestone

Extend the local AMP fixture to let a third distinct synthetic player ask while the only model slot is occupied and the queue is full. Verify the reviewed busy reply, a queued timeout within 17.5 seconds, and a successful subsequent request after cancellation. Check that the offline reference path responds promptly under load and that interrupted AMP polling resumes without replaying earlier requests. Phase 02 already verified the inference unit's controlled restart. This milestone focuses on recovery through the Minecraft adapter.

Then scope an attended Minecraft playtest with a small consenting group asking normal Spanish and clearly English questions at their own pace. Include a known reference, an unknown question, and a model-generated joke. Review language, accuracy, brevity, and tone alongside waiting-line counts and client-observed response timing. Ask for separate approval before running the live window.

### Local overload and recovery result

The synthetic AMP adapter test verified that a full generation queue produces a reviewed fallback for the extra player, that the offline reference path still replies under load, and that a queued request can time out within its original 17.5-second budget without starting inference. A subsequent request generated a reply. A loopback AMP fixture dropped one poll. The foreground pilot stopped, and a fresh invocation discarded the initial console delta and delivered exactly one reply to a new request. Automatic reconnect remains outside this pilot.

All 27 tests passed with `python3 -B -m unittest discover -s tests -v`. Minecraft, AMP permissions, and inference settings were untouched during these checks. The next step is a local, bounded mixed-question pilot mode with a defined participant and request limit before the attended playtest. [Queue fixture](../../tests/test_amp_adapter.py) · [Polling fixture](../../tests/test_amp_pilot.py)

### Bilingual playtest preparation

The foreground AMP pilot now accepts up to three explicitly selected players and at most six addressed requests in a three-minute admission window. It drains accepted work within each request's original 17.5-second deadline. It uses the offline matcher for reviewed Minecraft facts, bilingual fallback lines for unknown questions, and one CPU model slot for supported jokes. Console output uses private `tellraw` replies. The diagnostic log records route, language, player number, delivery outcome, and timings. No text or usernames are retained there. Players can ask at their own pace. [Pilot code](../../oracle_minecraft/amp_pilot.py) · [Playtest fixtures](../../tests/test_amp_pilot.py)

All 29 local tests passed with `python3 -B -m unittest discover -s tests -v`. The new tests cover both languages, ignored outsiders and duplicate events, the request cap, and completion of work admitted before the window closed. The ignored archive `build/oracle-amp-playtest.pyz` passed its CLI smoke check. SHA-256 is `0d419f9a43f0fdf63c5b838d888981bb3aeebaa1f0683f86661eae50f5d4785f`.

**Proposed live window for separate approval.** Run the following foreground command for the two returning, consenting players. Use the two existing private forward procedures and the already granted Minecraft role. Check both endpoints and confirm the agreed host memory floor before opening the window. Each player asks one known question, one unknown question, and one supported joke. Suggested Spanish probes are `Oracle, ¿dónde consigo élitras?`, `Oracle, ¿quién robó mi cofre?`, and `Oracle, contame un chiste sobre grava`. Suggested English probes are `Oracle, what do zombies drop?`, `Oracle, where is my house?`, and `Oracle, tell me a joke about gravel`. The intended run uses two generations. The command caps the window at six accepted requests, six private final replies, and up to one interim line per started check. In the worst case, all six admitted requests could ask for generation. Queue capacity and deadlines remain bounded. Stop on unexpected routing or recipients, host headroom below the floor, or service degradation.

```bash
python3 -B build/oracle-amp-playtest.pyz \
  --amp-url 'http://127.0.0.1:<instance-web-port>' --amp-socket "$oracle_pilot_dir/amp.sock" \
  --direct-instance --username oracle-pilot --password \
  --playtest-player '<first-consenting-player>' --playtest-player '<second-consenting-player>' \
  --inference-socket "$oracle_pilot_dir/model.sock"
```

Verify both players receive only their own replies and review language, factual correctness, brevity, and tone. Compare AMP acknowledgments with client-observed timings when available. Record any fallback, timeout, missing reply, or duplicate notice. To end the test early, interrupt the foreground process and close both forwards. At teardown verify that the forwards are closed and the original inference service is healthy and loopback-bound. Keep the standing AMP permission as approved. No live connection or service change was made during this local milestone.

### Live bilingual playtest result

The owner authorized the two-player window. Both endpoints passed their preflight checks and all six planned questions were admitted. AMP acknowledged six private final replies within the 17.5-second deadline. The two model checks each sent one interim message after three seconds. The four offline replies sent no interim messages. No request timed out.

| Probe | Spanish AMP acknowledgment (s) | English AMP acknowledgment (s) | Spanish client log (s) |
| --- | ---: | ---: | ---: |
| Reviewed Minecraft fact | 0.267 | 0.413 | 0 |
| Reviewed uncertainty reply | 0.479 | 0.645 | 1 |
| Generated joke | 5.862 | 6.865 | 6 |

The owner confirmed that both players received answers to all three questions each. The first player's Java log recorded the three Spanish replies and one interim line, with zero unpaired Oracle messages. Client timings have one-second resolution. The other player's client timing and English joke assessment are still unavailable. The Spanish fixed replies matched the reviewed strings. The ten-word model reply mixed in the English word “gravel” and read as an observation without a clear punch line, although it passed the existing Spanish content filter. The current model request uses the English topic label even when it asks for Spanish output. Localize that label and regression-test the result as a next quality check.

The foreground pilot exited at the request cap. Both private forwards and their sockets were removed and the inference service remained active on IPv4 loopback with health `ok`. Guest available memory after the run was 5,671,620 KiB. The standing AMP permission remains enabled. Continue to track bilingual humor quality, tail latency, and live overload and adapter recovery before broader rollout.

### Spanish joke prompt correction

The inference adapter now sends the full Spanish joke request and all six supported topic labels in Spanish. Its Spanish instructions request one short, fictional Minecraft joke with a clear punch line. The English request, model settings, and response checks retain their previous behavior. Local coverage checks every supported Spanish topic and the default topic, plus the outgoing Spanish and English requests through the mock streaming backend. All 30 tests passed with `python3 -B -m unittest discover -s tests -v`. The local archive `build/oracle-amp-playtest-localized.pyz` passed its CLI and archive checks. SHA-256 is `7aba0859a62e35e5efe6a10d5f2e13ab74ac02ee9e1be19b309450d8f3c176a9`. [Inference request code](../../oracle_minecraft/inference.py) · [Local prompt tests](../../tests/test_minecraft_prototype.py)

The follow-up quality check is two sequential synthetic gravel requests, one in each language, via the existing model-only SSH forward. Use the deployed single-slot model and the pilot's normal token cap, sampling settings, and response checks. Confirm host memory headroom first. Record duration, first-token time, language, topic, and whether the reply contains a punch line. Stop on service degradation and close the forward afterward. This check exercises generated output without connecting to Minecraft or changing the services.

The owner confirmed host headroom and authorized the two-request check. Both replies passed the adapter checks for language, length, and formatting. The Spanish sample used “grava” and stayed in Spanish. Its ending was abrupt and the punch line remained unclear. The English sample stayed in English and used a mild comparison. These two sampled replies verify the prompt path and provide exploratory quality observations. A reviewed set of synthetic prompts and repeated samples is still needed to assess humor consistently.

| Language | Backend first token (s) | Backend completion (s) |
| --- | ---: | ---: |
| Spanish | 4.387 | 6.233 |
| English | 3.991 | 5.510 |

Health passed before both requests and after the run. The temporary inference forward and socket were removed. No Minecraft connection or service change was made. For the next quality check, compare the localized prompt with a prompt containing a reviewed joke example, using synthetic topics and human review of the punch line, naturalness, and dryness in both languages.

### Matched joke-prompt comparison

The model-only comparison uses gravel, lava, and creepers in Spanish and English. The baseline is the localized pilot prompt. The candidate adds one original deadpan pickaxe joke as a style example, translated for each language. Both variants use the same six requests, seed 73, temperature 0.7, the pilot's 64-token cap and 17-second backend deadline, and one inference slot. Three pairs run the baseline first and three run the candidate first. The comparison prints A/B labels for review and saves the mapping and exact request bodies to a private file. Judge topicality, natural phrasing, a clear payoff, dry tone, and language. Keep this comparison separate from a human-scored acceptance run. [Comparison script](../../benchmarks/scripts/compare_minecraft_joke_prompts.py)

```bash
python3 -B benchmarks/scripts/compare_minecraft_joke_prompts.py \
  --model-socket "$oracle_pilot_dir/model.sock" \
  --private-output '<new-private-output-file>'
```

The local fixture verified paired request construction, balanced ordering, hidden variants in reviewer output, and exactly twelve generated requests at most. The existing private model forward suffices for a live comparison. Confirm the host headroom floor, check the service before each request, and close the forward when complete or if the service degrades. The candidate stays in the benchmark until the results justify a pilot change.

The owner confirmed the host headroom floor, and all twelve requests completed through the model-only forward. The assistant scored the samples before reading the variant mapping. A score of 2 means a clear topical payoff with natural, dry wording, 1 means a recognizable but weak joke, and 0 means an unclear joke or no usable reply. This is a single exploratory assistant review at one seed. Human quality assessment remains open.

| Prompt | Usable replies | Spanish score (out of 6) | English score (out of 6) | Median first token (s) | Median completion (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 5/6 | 2 | 3 | 4.223 | 6.499 |
| With style example | 6/6 | 2 | 5 | 4.959 | 7.014 |

The example won three matched pairs, lost one, and tied two. The English gravel replies were identical. The English creeper baseline produced no usable reply, and the candidate produced a weak joke. In Spanish, a better gravel reply and a weaker lava reply offset one another. Neither Spanish variant produced a strong joke on these samples. The candidate's median completion cost was 0.515 seconds. The scoped next quality step is to choose a stronger Spanish example and collect blinded human ratings on more samples and seeds before changing the pilot prompt.

Model health passed before every request and after the run. The service process and restart counter were stable, the IPv4 listener stayed on loopback, and guest swap counters did not change. Guest available memory was 5,672,184 KiB before and 5,684,060 KiB after. The forward and socket were removed. Exact synthetic requests and results are retained privately. The run used Python 3.9.6 and curl 8.7.1.

### Spanish follow-up preparation

The comparison script's `--spanish-followup` mode pairs the current Spanish prompt with a new dry example about a wooden pickaxe. It tests gravel, lava, and creepers with seeds 73 and 211, totaling twelve sequential requests. The 64-token cap, temperature, deadline, and balanced A/B ordering follow the first comparison. The local fixture verified both benchmark modes, matched settings inside each pair, and no variant labels in reviewer output. After the model-only run, present the six pairs in Spanish and have a human choose A, B, a tie, or neither before revealing the labels. The production prompt stays outside this experiment.

### Spanish follow-up execution

The owner confirmed host headroom. The model-only run completed all twelve requests, with valid formatted replies in 6.490–8.354 seconds of backend time. Service health passed before each request and after the run. The inference process and restart counter stayed stable, the listener stayed on loopback, and guest swap counters were unchanged. Guest available memory was 5,681,764 KiB before and 5,689,904 KiB after. The temporary forward and socket were removed.

The private review sheet contains the exact twelve replies grouped into six A/B pairs. It omits variant identities, timing, and seed. The owner preferred the current prompt in pairs 2, 3, and 5. Neither reply met the bar in pairs 1, 4, and 6, with pair 4 described as equally bad. The revised example won no pair and was not adopted.

The owner also raised a product requirement against default responses. The current pilot generates the creative replies and uses fixed text for reviewed Minecraft facts, uncertainty, busy and timeout responses, and waiting notices. The joke example was benchmark input only. Before changing the reply path, confirm how Oracle should behave when a fresh response is unavailable, including during backend outages or after the deadline.

### Generated character mode and timing

The owner asked Oracle to respond as a Minecraft character in its own words and prioritized the quality of the first reply over the original three-second cue. The new opt-in `--character-playtest` mode generates an answer for each addressed request. Conservative matches supply a vetted fact in the reply language as model context. Spanish is the default. A clearly English request uses English. The model is prompted to admit uncertainty with dry humor and avoid inventing facts about the private server.

For this mode, the 20-second deadline starts at the AMP event timestamp and includes time waiting for the model slot. The AMP delivery margin is 0.5 seconds. At nine seconds Oracle can send one waiting quip if inference has started and the first token is still pending. Requests that are still queued or already streaming skip the interim line. A final answer is sent as soon as it is ready. A timeout, overload, invalid generation, or backend failure uses a one-use fictional quip generated before the session. The startup preparation requests six waiting and six terminal lines in each language, in four serial batches. They are validated and held in memory for the six-request window. A complete batch failure stops the pilot before it listens. Delivery still depends on a working AMP connection.

All 35 local tests passed with `python3 -B -m unittest discover -s tests -v`. New checks cover suppression for queued and already streaming requests, terminal fallback under a deadline, and AMP acknowledgment timing with the 20-second budget. The ignored archive `build/oracle-amp-character.pyz` passed its packaged CLI and integrity checks. SHA-256 is `6bd600f77c731a5ce517ecf5e3a9711dcd5a5450f27ff5e61c3fe6dead639dd1`. [Engine timing](../../oracle_minecraft/engine.py) · [AMP playtest code](../../oracle_minecraft/amp_pilot.py)

The next verification is a model-only run over the private inference forward. After a current host headroom check, make one attempt at each of the four quip batches, then run three synthetic player prompts through the character request path. Check Spanish and English, a known fact, uncertainty about private server state, and casual chat. Verify the batch count, factual grounding, distinct lines, tone, completion time, and service health. Stop on model or host degradation and close the forward. Minecraft and the standing AMP permission are outside this model-only check.

### Character model-only result

After the owner confirmed host headroom, the four preparation batches produced 24 lines that passed the initial format and uniqueness checks. Total batch generation took 53.0 seconds. The Spanish waiting samples included unrelated jokes, and a sampled English waiting line claimed to check a wiki. Some terminal lines failed to communicate uncertainty. Format compliance alone proved insufficient to support a live window.

| Synthetic request | First token (s) | Model completion (s) | Review |
| --- | ---: | ---: | --- |
| Spanish Minecraft fact | 5.811 | 8.438 | Correctly directed the player to item frames inside End ships |
| English question about private server state | 4.977 | 6.497 | Speculated about a player with permissions instead of acknowledging missing evidence |
| Spanish casual remark | 5.658 | 8.554 | Generated a relevant, conversational response |

Inference stayed healthy, the service process and restart count stayed stable, and guest swap counters were unchanged. Guest available memory was 5,681,616 KiB before and 5,680,912 KiB after. The private model forward and socket were removed. No Minecraft connection was opened.

The local revision now requires waiting lines to indicate a wait and terminal lines to indicate uncertainty, and filters references to unavailable sources. Waiting lines are optional when too few fit. A session still needs six distinct terminal lines in each language before it opens. The prompt now explicitly asks for uncertainty on recognized private-server questions, and a reply without an uncertainty cue is treated as an abstention in that case. These checks cover the observed failure modes and do not establish broad factual accuracy. All 36 local tests passed. The ignored `build/oracle-amp-character-validated.pyz` archive passed its CLI and integrity checks, with SHA-256 `1fbe8a444829b0b0226bd7e7fa11aeb4143520072657845119da6d87e47a990e`. The revised preparation and English private-state reply still need a bounded model-only retest before Minecraft use.

### Targeted character retest

With fresh host headroom confirmed, the packaged validator accepted one optional Spanish waiting line and rejected the Spanish terminal batch for insufficient valid lines. Startup stopped before the English batches. The English private-state sample took 7.624 seconds, admitted uncertainty, and still implied an unverified break-in. The two remaining calls in the five-request retest verified local corrections. Preparation now uses a dedicated batch prompt without the conversational persona examples. A recognized private-state request supplies a neutral description of the knowledge gap instead of repeating the player's unverified premise.

The corrected Spanish terminal batch supplied all six distinct lines in 17.893 seconds. Several sounded awkward, leaving naturalness open. The corrected English reply took 7.871 seconds, clearly said it could not see into the private server, and made no claim about a break-in. The result verifies the two targeted paths for one sample each. A complete bilingual startup with the corrected batch prompt is still pending.

All 36 local tests passed. The ignored `build/oracle-amp-character-v2.pyz` passed CLI and integrity checks. SHA-256 is `abfe9e52445ae96e43d1f5510b0216ac67bbef59ad45f95512da340560d37ace`. The inference service passed health checks and stayed loopback-bound, with unchanged process, restart count, and swap counters. Guest available memory was 5,676,196 KiB before and 5,680,372 KiB after. The temporary model forward and socket were removed. No Minecraft connection was opened.

### Bilingual fallback capacity and pilot proposal

With the host headroom confirmed, the full v2 startup stopped after two batches. The Spanish waiting batch produced zero eligible lines in 15.258 seconds. The Spanish terminal batch produced fewer than the required six in 17.418 seconds. Preparation could not reach the English batches. The inference service stayed healthy.

The local v3 revision now caps the playtest at the smaller of the Spanish and English terminal reserves, up to six total requests. Both languages need at least one valid line. This preserves a fallback for every accepted request regardless of its language and avoids requiring six usable candidates to open a smaller pilot. The terminal prompt gives short examples of how to acknowledge uncertainty, without supplying complete answers. In the remaining two approved model calls, Spanish and English each produced six eligible terminal lines in 21.340 and 19.071 seconds. A simulated outage delivered one generated line per language before deadline. Optional waiting-line preparation was skipped in these two calls.

An English candidate speculated about a server crash and a Spanish candidate implied saving the player's question. A local replay with the final unsupported-claims check kept five lines per language. Some accepted quips still sounded awkward. All 36 local tests passed, including the reduced request cap. The ignored `build/oracle-amp-character-v3.pyz` archive passed CLI and integrity checks. SHA-256 is `a92b02e0eea3a1a66ee55a89bf54e5797573e796aabcdeeba9920c5b6e6baab9`. Inference stayed active and loopback-bound with unchanged process, restart count, and guest swap counters. Guest available memory was 5,673,664 KiB before and 5,678,884 KiB afterward. Both model-only checks passed ending health checks. The temporary forward and socket were removed.

**Proposed live Minecraft window for separate approval.** Use the existing two private SSH forwards for one attended window with two consenting players. Confirm host headroom and both endpoints first. Startup performs up to four serial model batches. Cue the players only if `amp_listening` reports at least two requests available. Each player asks one normal question, preferably one Spanish question with a reviewed fact and one English question about an unobservable server event. They can ask at their own pace. The pilot runs for at most three minutes after preparation and admits at most six total requests, capped by the live reserve. It can send one optional waiting quip and one final private reply per admitted request.

```bash
python3 -B build/oracle-amp-character-v3.pyz \
  --amp-url 'http://127.0.0.1:<instance-web-port>' --amp-socket "$oracle_pilot_dir/amp.sock" \
  --direct-instance --username oracle-pilot --password --character-playtest \
  --playtest-player '<first-consenting-player>' --playtest-player '<second-consenting-player>' \
  --inference-socket "$oracle_pilot_dir/model.sock"
```

Verify that both clients see only their own private replies, review their naturalness and grounding, and compare chat receipt with AMP acknowledgments. Stop on a wrong recipient, unjustified claim, host headroom below the floor, or degradation of an existing service. If startup fails or admits fewer than two, end the run before the cue. Roll back by interrupting the foreground pilot and closing both forwards. Keep the previously approved AMP access and verify inference health after teardown.

### Solo live character playtest

The owner approved a one-player variation of the attended window and confirmed host headroom. The v3 archive completed bilingual startup, announced an adaptive capacity of four, and admitted two sequential requests from the selected vanilla client. The Spanish fact question received a correct reply. Its generated wording matched the supplied offline fact verbatim, so this sample does not demonstrate varied factual phrasing. The English private-state question produced a brief in-character admission that Oracle could not see the server and made no accusation.

| Probe | AMP event to model start (s) | Model first token (s) | AMP final acknowledgment (s) | Java client final reply (s) |
| --- | ---: | ---: | ---: | ---: |
| Spanish elytra fact | 0.519 | 5.868 | 9.207 | 10 |
| English private-state uncertainty | 0.061 | 5.529 | 7.906 | 8 |

Both replies were generated within the 20-second budget. There were no waiting lines, timeouts, fallbacks, or unpaired Oracle messages in the owner's client log. Java timings start at the local chat echo and have one-second resolution. The fact check had already begun streaming before the nine-second cue, so it correctly produced a single reply. Solo throughput, playtest humor and user ratings, varied exact-fact phrasing, and live character-mode queue and outage behavior remain distinct questions.

The foreground pilot was stopped after both planned replies, and both private forwards and sockets were removed. Inference health returned `ok`, and the process, restart count, loopback binding, and swap counters stayed stable. Guest available memory was 5,673,580 KiB before and 5,679,676 KiB afterward. The standing AMP permission stays in effect.

### Solo natural-chat follow-up

The owner approved another attended solo window and confirmed host headroom. The same v3 archive prepared an adaptive capacity of two and automatically closed after two replies. Both admitted messages were clearly English and had no matching offline fact. The Java client captured both English replies, at eight and seven seconds from the respective chat echoes. AMP acknowledged the private replies at 8.006 and 6.605 seconds. Both were generated in one model pass with no interim or duplicate messages.

The two suggested probes were not captured as admitted requests. The follow-up provides delivery and timing evidence for player-chosen English chat. The owner judged both replies natural. The first made sense but could have been funnier. The second was rude in a funny way the owner liked. Treat this as one player's reaction to these two replies. Continue checking whether the humor fits each exchange and how naturally Oracle phrases reviewed facts. Only route, language, length, latency, and aggregate feedback were retained from this window. Both forwards and sockets were removed. Inference health returned `ok`, and the process, restart count, loopback binding and swap counters remained stable. Guest available memory was 5,676,960 KiB before and 5,684,904 KiB afterward.

### Two-player character-mode validation

The local AMP playtest fixture now holds the first model check open while a second player queues. It verifies independent private recipients and use of the prepared uncertainty line if the queued check abstains. A separate real-clock fixture uses the default 20-second character budget. The second request waits more than 18 seconds, its final model check is canceled, and AMP's mock publisher receives the English fallback before the original deadline. Both players receive exactly one private reply and no waiting line in that scenario. All 37 tests passed with `python3 -B -m unittest discover -s tests -v`. The shipping code and v3 archive were unchanged. [Character playtest fixture](../../tests/test_amp_pilot.py)

The live verification requires both consenting players and the existing private-forward setup. Reuse the scoped character playtest command above. At the listening cue, the first player can ask a reviewed Spanish fact such as `Oracle, ¿qué sueltan los zombis?`. The second can send a clearly English casual remark such as `Oracle, my castle looks like a toaster with windows.` as soon as the first question appears in chat. Sending before the first answer gives the second request a chance to queue. Use one request per player and stop after the pair. Verify overlap and private receipt separately from answer accuracy, language, and humor. The reported event-to-backend interval includes AMP intake as well as time in the queue. End before the cue if startup can accept fewer than two requests.

### Real-model overlap with simulated players

Two back-to-back requests from the same username exercise the per-player admission rule and may return a busy quip. With only the owner available, the owner confirmed host headroom for a separate two-request check. The v3 character pilot used two synthetic players and a local AMP event and delivery fixture. A Spanish Minecraft fact and an English casual remark arrived 0.8 seconds apart. The fixture prepared synthetic terminal lines and supplied no waiting lines so the run measured only the two real model calls.

| Probe | Admission to model slot (s) | Synthetic event to captured private reply (s) |
| --- | ---: | ---: |
| Spanish zombie drops | 0.000 | 9.475 |
| English casual remark | 8.628 | 15.846 |

The real CPU backend handled one generation at a time. Both complete answers cleared the 20-second budget and each command targeted exactly its own synthetic player. The Spanish answer preserved the reviewed drops and the English answer addressed the player's remark. There were no timeouts or terminal fallbacks. This verifies real-model overlap and the adapter's command targets. Minecraft client receipt and privacy with two actual players remain open. Inference health returned `ok`, service and guest swap counters stayed stable, and the temporary model forward and socket were removed. Guest available memory was 5,680,460 KiB before and 5,684,852 KiB after.

### Startup resilience while awaiting an in-game pair

Character startup now prepares both required terminal reserves before generating optional waiting lines. A capped, oversized, or empty waiting batch leaves that language without an interim line while preserving final replies. A missing final reserve, unexpected model, or transport failure still stops startup. The engine also skips a waiting cue if its one-use pool is empty. The 20-second deadline and adaptive request limit are unchanged.

All 38 local tests passed with `python3 -B -m unittest discover -s tests -v`. The fixtures verified that a capped Spanish waiting batch still permits private replies and that required-content or transport failures stop preparation. The ignored archive `build/oracle-amp-character-v4.pyz` passed CLI and archive checks. SHA-256 is `398a3f78b393de47304e58de991fa9a61e902df434931f3dfbe75edf35d47157`. This revision was tested locally. Any two consenting Minecraft accounts can run the existing overlap procedure with the v4 archive once both are available.

### Public replies with player attribution

The owner specified that Oracle's replies should appear in shared Minecraft chat. The earlier private test established that Oracle can answer each player separately, and the owner accepted that evidence for now. Future character playtests can use `--public-replies` so all online players see a line such as `[Oracle → Player] <generated reply>`. Oracle still processes each addressed request individually. The validated requester name appears in the label, while the audience is the fixed `@a` selector. AMP acknowledgment records still use player numbers. A request's final answer, waiting quip, or fallback uses the same audience and attribution. The earlier private pilot modes remain available.

The local fixture submitted two requests and captured exactly two public commands labeled for their respective players, including a generated answer and a fallback. It verified that the AMP payload contains only the console command and that acknowledgment records remain attached to the correct requester. All 39 local tests passed with `python3 -B -m unittest discover -s tests -v`. The ignored archive `build/oracle-amp-character-v5.pyz` passed CLI and integrity checks. SHA-256 is `16a8bbb8608d6dc8ab0d57dce9dee75ebc61508e65c3869bb422e3522427c79b`.

For the next attended public playtest, use the existing character command with the v5 archive and add `--public-replies`. An initial single-player run can confirm the public attribution format in the vanilla client. When another player is online, one observer can confirm shared visibility without needing to send a request.

### Open public session

Players use normal Minecraft chat, for example `Oracle, ¿qué sueltan los zombis?`. In `--public-session`, one operator opens the session and all players on the instance can address Oracle, including players whose names were unknown at startup. Oracle broadcasts each reply with the requester's name. Ordinary chat and replayed events do not trigger replies. The adapter assigns numbers only to admitted players for diagnostics, and the shared model slot and per-player pending limit still apply.

```bash
python3 -B build/oracle-amp-character-v6.pyz \
  --amp-url 'http://127.0.0.1:<instance-web-port>' --amp-socket "$oracle_pilot_dir/amp.sock" \
  --direct-instance --username oracle-pilot --password \
  --inference-socket "$oracle_pilot_dir/model.sock" --public-session
```

The foreground session opens for three minutes after preparation and accepts up to six requests, capped by the bilingual fallback reserves. It keeps the 20-second request deadline. All 40 local tests passed. The packaged CLI successfully ran a mock public session for a player with no prior setup. The ignored archive `build/oracle-amp-character-v6.pyz` passed integrity checks. SHA-256 is `7ad1dc40a4f723e77f2819ecd5690dc6c868d9afd13df492caa4058fe2d151d9`. This change has been tested locally.

The attended session still needs an operator and both private connections. Continuous availability when the owner is away requires a persistent adapter on an approved host with a service lifecycle, bounded admission, recovery after AMP and inference outages, and non-interactive authentication. Propose and approve that deployment separately.

### Always-on bridge implementation and staged rollout

The owner approved the goal of a server-side bridge that reconnects without the Mac. The new foreground service entry point runs continuously, uses the public chat audience, reconnects to AMP with bounded backoff, and discards console history at each session start. It never retries ambiguous console sends. Final fallback reserves are bounded by language and replenished only during idle time. Player work takes priority over reserve generation. The deployment draft uses a dedicated Minecraft-side service account and a separately restricted, forwarding-only SSH identity on Oracle. [Bridge code](../../oracle_minecraft/amp_bridge.py) · [Deployment, verification, and rollback](minecraft-bridge-deployment.md)

All 44 local tests passed with `python3 -B -m unittest discover -s tests -v`. The fixtures cover lost delivery acknowledgment and reconnect, stale chat suppression, idle-refill cancellation, rejected credentials, and credential-file permissions. The ignored `build/oracle-minecraft-bridge.pyz` passed its CLI and integrity checks. SHA-256 is `24c23c02b0f51b154b70f9661223cef3788b038edbe6971b77a9520f06975985`. Oracle's read-only preflight confirmed systemd 257, OpenSSH 10.0p2, and the existing active loopback inference unit. The Minecraft-side unit files and SSH restrictions remain uninstalled and require the scoped access approval in the deployment proposal.

The owner is open to a faster model or more VM resources if a repeatable improvement is demonstrated. The current inference model and VM allocation supply the rollout baseline. Compare an already verified smaller candidate on matched bilingual prompts before any model switch. Consider a separate CPU trial if live queue and CPU measurements justify it, and more RAM when measured pressure or swapping warrants it.
