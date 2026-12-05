# Oracle automatic restart recovery

*December 2, 2026*

The owner approved one controlled failure of the Oracle inference process. The check targets the main process of the existing systemd unit. It interrupts any Oracle request in flight. The unit is configured to restart on failure with a three-second delay. The snapshot, VM, and other services are outside the test.

## Test and recovery

With a read-only observer already checking the unit and loopback endpoint, the owner runs the following once with interactive sudo on the Oracle guest.

```bash
sudo systemctl kill --kill-whom=main --signal=SIGKILL oracle-inference.service
```

Verify the automatic restart counter advances by one and the active service has a different main process. Then check the original model, template hash, one slot, the IPv4 loopback listener, boot enablement, healthy HTTP, and a completed streamed reply. Measure the observed outage from the first failed HTTP probe to the first healthy probe against the replacement process. Polling introduces measurement uncertainty.

If readiness does not return within 45 seconds of the first failed probe, review the unit status and journal. Avoid repeating the kill. Restore the existing unit with an owner-authorized interactive start if the unit is inactive and the cause permits it. [systemd kill command](https://www.freedesktop.org/software/systemd/man/latest/systemctl.html) · [Service configuration](../../configs/systemd/oracle-inference.service)

## Results

The owner triggered the test at approximately 22:12 EST. The first unavailable probe was at 22:12:02.776 and the replacement process was healthy at 22:12:11.379, an observed interval of **8.60 seconds**. Systemd moved through auto-restart and started a new main process. The restart count advanced from zero to one, and the unit remained enabled. The original Qwen3.5-4B model and template, one slot, and the single IPv4 loopback listener passed verification. [Recovery event records](../../benchmarks/results/oracle-restart-recovery-2026-12-02.jsonl)

The post-recovery Spanish smoke response completed in **1.81 seconds** with the expected text. The guest swap counters stayed at 57 pages in and 959 out. This was one controlled process failure. Reboot, repeated failures, and recovery with a live chat request in flight remain separate cases.
