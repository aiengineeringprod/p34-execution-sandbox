# Threat model (STRIDE)

Scope: the execution sandbox service and its host or container runner. Assets: the host filesystem and
network, the service's credentials and database, other tenants' records, and the audit trail.
Untrusted: the code and arguments in every request, which the model may have produced after reading
untrusted content.

| Threat | Example | Control | Test |
|---|---|---|---|
| Spoofing | Caller claims another tenant in the body | Identity must match the API key's tenant and caller | `test_identity_must_match_the_credential` |
| Tampering | Model writes outside its workspace | Write guard; cwd is the workspace; container root read-only | `test_writing_outside_the_workspace_is_blocked`, scenario S20 |
| Repudiation | A run is denied or killed with no record | Every outcome is a record; audit event per transition | `test_audit_is_scoped_by_role` |
| Information disclosure | Read `/etc/passwd`, print the environment | Read guard; environment cleared; digests not content | `test_reading_outside_the_sandbox_is_blocked`, `test_secrets_in_the_parent_environment_do_not_reach_the_sandbox` |
| Information disclosure | Cross-tenant read of a record | Tenant scope on every read; 404 for others | `test_tenant_isolation_hides_other_tenants_records` |
| Denial of service | Infinite loop, fork bomb, output flood | Deadline, guard, output cap, concurrency cap | `test_fork_bomb_is_blocked_and_killed_quickly`, `test_oversized_output_is_killed_and_capped`, `test_six_concurrent_runs...` |
| Elevation of privilege | Spawn `sh -c` through the allowlist | Command allowlist; no shell; subprocess blocked by guard | `test_subprocess_spawning_is_blocked`, `test_unknown_command_is_rejected...` |
| Elevation of privilege | Viewer requests fault simulation | Operator-only simulation | scenario S10 |
| Exfiltration | Network connect, DNS lookup | Socket and name-lookup guard events; `--network none` | `test_network_access_attempts_are_blocked` |

## Residual risks

- The host backend's guard is an in-process control. Native code, `ctypes` misuse on platforms where
  the events are not raised, or kernel exploits are outside its reach. Use the container or a VM for
  untrusted tenants.
- macOS does not enforce the address-space limit; a memory bomb can allocate on the host.
- Retained content: captured output (up to the cap) is stored in the execution record. Retention
  rules are deferred.
- Shared concurrency limiting across replicas is deferred; each replica enforces its own cap.

## Human intervention

`unknown_outcome` and `failed` records carry explicit retry guidance. Operators review the audit trail
before any rerun of side-effecting work.
