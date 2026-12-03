export type Role = "operator" | "viewer";
export type Session = { tenant_id: string; caller_id: string; role: Role };
export type Simulation = "none" | "spawn_fail_once" | "lost_after_start";
export type RunnerName = "subprocess" | "docker";
export type ExecutionStatus =
  | "submitted" | "sandboxed" | "running" | "output_captured" | "completed" | "killed" | "rejected" | "failed"
  | "unknown_outcome";

export type Stage = { name: string; outcome: "pass" | "fail" | "info"; code: string | null; detail: string | null };
export type RunOutput = {
  exit_code: number | null; termination: string; stdout: string; stderr: string; stdout_truncated: boolean;
  duration_ms: number; violation: string | null;
};
export type ErrorInfo = { category: string; code: string; message: string; retryable: boolean };
export type ResourceLimits = {
  runner: RunnerName; deadline_seconds: number; memory_mb: number; max_output_bytes: number; max_processes: number;
  max_file_bytes: number; network: "none"; filesystem: string;
};
export type ExecutionRecord = {
  id: string; request_id: string; tenant_id: string; caller_id: string; purpose: string; command: string;
  runner: RunnerName; status: ExecutionStatus; stages: Stage[]; limits: ResourceLimits; result: RunOutput | null;
  error: ErrorInfo | null; attempts: number; idempotency_key: string; policy_version: string; trace_id: string;
  args_sha256: string; code_sha256: string | null; arg_count: number; created_at: string; updated_at: string;
  latency_ms: number;
};
export type CommandEntry = {
  name: string; title: string; description: string; argv_template: string; allowed_for_caller: boolean;
  reason: string | null;
};
export type TaxonomyEntry = { category: string; retryable: boolean; http_status: number; meaning: string };
export type PolicySummary = {
  policy_version: string; tenant_commands: Record<string, string[]>;
  tenant_max_deadline_seconds: Record<string, number>;
  bounds: Record<string, number[] | number>;
  limits: { max_concurrent_runs: number; max_processes: number; max_file_bytes: number; max_runner_attempts: number; network: string };
  runners: Record<string, string>; docker_enabled: boolean;
};
export type AuditEvent = {
  id: string; tenant_id: string; caller_id: string; request_id: string; execution_id: string; event_type: string;
  status: string | null; code: string | null; command: string | null; created_at: string; detail: Record<string, unknown>;
};
export type ApiOperation = { path: string; method: string; summary: string };
