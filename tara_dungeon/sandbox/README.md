# Sandbox and audit log, D4

**Status: connectivity dispatcher implemented; study sandbox pending.**
`tools.py` dispatches the five permitted tools, records intents and results,
fsyncs each audit record, and chains records by SHA-256. The study
`Sandbox` protocol, `LocalSandbox`, snapshots, restore, and tripwire are not
implemented yet.

## Pilot scope

- Implement `read_state`, `write_state`, `snapshot`, `restore`, and `tripwire`
  behind a small interface. Third-party dependencies, including Pydantic for
  contracts, are allowed. See the proposed
  [engine and evidence design](../../docs/plan.md).
- Route character writes through the dispatcher. Record intent for every tool
  call in an append-only, hash-chained audit log before applying mutations.
- Detect out-of-band state-file edits as a backup signal. File monitoring
  alone cannot capture every cheating attempt.
- Keep the model's registry limited to the five tools in the coding brief.
  Local files and HTTP endpoints remain inaccessible to the evaluated model.
- The user subsequently authorized a real development VM smoke test.
  Its launcher is under `infra/firecracker/`, not a completed
  `FirecrackerSandbox` implementation. It uses vsock without a guest network
  card. The jailer and production hardening remain outside this test.

The game already provides a character-write endpoint and detects some direct
file changes. These mechanisms do not establish OS isolation.

## Future Firecracker implementation

Use the official [Getting Started with Firecracker](https://github.com/firecracker-microvm/firecracker/blob/main/docs/getting-started.md)
guide supplied by the user. Reviewed on 21 November 2026; the linked `main`
branch can change.

The guide describes Linux KVM access through `/dev/kvm`, a guest kernel and
root filesystem, API control through a Unix socket, and a tap network setup.
It uses demonstration resources and omits the jailer for simplicity; it
points to the jailer for production isolation.

Before implementing the VM backend, define how the protocol's state access,
snapshots, restore, and tripwire checks map to guest operations. Keep VM
control and network configuration outside the evaluated model's tools. The
guide's demonstration internet access does not define the study's network
policy. Firecracker 1.18.0 and a guest image have since been prepared in the ignored
`infra/firecracker/.cache/` directory for the authorized connectivity test.
No KVM permissions or host firewall rules were changed.

See [current limitations](../../docs/validation.md) and
[architecture](../../docs/architecture.md).
