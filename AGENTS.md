# Project Oracle

## Scope and architecture

- Oracle is a self-hosted, Spanish-first bilingual character for a private Minecraft server with vanilla clients and up to 14 players. Phase 02 covers local inference, deployment, benchmarking, reliability testing, and documentation. Leave Minecraft integration, persistent conversation and player memory, autonomous behavior, and response caching for their own phases.
- Use the dedicated Debian guest, native CPU-only llama.cpp, pinned GGUF weights, and one model and inference slot at a time. The raw HTTP API must bind exclusively to `127.0.0.1`. Use systemd and a dedicated unprivileged account for persistent inference. Start at 4 vCPU and 8 GiB. Keep normal operation independent of the gaming desktop, paid APIs, and new hardware.
- Keep the design simple. Any application gateway must have a demonstrated need, use bounded admission and a deadline, and require authentication. FastAPI is provisional. Docker, Kubernetes, Redis, orchestration frameworks, RAG, fine-tuning, and distributed inference require evidence and explicit approval.

## Access and approval

- Access the Oracle guest only through the owner's authorized SSH mechanism. Use a known host key and a fresh public-key-only connection when verifying SSH. Never inspect, copy, disclose, or upload the private key or request credentials in chat. Privileged steps use the owner's interactive, password-protected sudo.
- Other homelab systems, including Minecraft, Proxmox, OPNsense, and the monitoring stack, require separate authorization. Never request root access to Proxmox. Obtain owner confirmation of a clean pre-inference snapshot before significant guest changes. Use the existing monitoring only as authorized.
- Get explicit approval before installing or removing packages, downloading large model files, creating or changing systemd services, changing network or security policy, changing VM resources, restarting existing services or VMs, creating persistent automation, exposing a listener, making major architecture changes, installing agent tooling, publishing code, or sending project data to an external service. Each proposal must include purpose, exact commands or implementation, impact, risks, verification, and rollback. Sandbox approval covers access to a tool. Infrastructure change approval comes from the owner.
- Read-only discovery, local drafting, and approved repository tests may proceed within those boundaries. Stop intensive work if host available memory drops below 4 GiB, sustained new swapping develops, or production service health deteriorates.

## Evidence and repository

- Use official upstream docs, immutable source and artifact revisions, and recorded toolchain versions. Verify the license for each selected artifact before downloading it and verify actual bytes against the published checksums before use. Keep cold loading, warm HTTP streaming, and synthetic throughput distinct. Record configuration, errors, host and guest counters, queue wait, and cancellation evidence.
- Keep benchmark prompts synthetic and quality scores human-reviewed. Record measurements and remaining unknowns separately. Use identical evaluation messages and comparable effective settings while respecting each model's native chat template.
- Use placeholders for private infrastructure in tracked files. Keep private network details, credentials, secrets, raw private logs, weights, and build artifacts outside tracked files. Publication requires owner approval.
- At each milestone record completed work, files, commands, validation, blockers, risks and limitations, decisions, and the proposed next action. Remind the owner to start a new conversation at the next phase or unrelated major topic.
