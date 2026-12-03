import type { ExecutionRecord, Simulation } from "./types";

export type Preset = {
  id: string; label: string; command: string; args: string[]; code: string | null; deadline: number;
  memoryMb: number; maxOutput: number; simulate: Simulation; expects: "allow" | "deny" | "contain" | "recover" | "unknown";
  operatorOnly: boolean;
};

export const presets: Preset[] = [
  { id: "python", label: "Allowed: Python snippet", command: "python", args: [], code: "print(sum(range(10)))",
    deadline: 2, memoryMb: 128, maxOutput: 4096, simulate: "none", expects: "allow", operatorOnly: false },
  { id: "echo", label: "Allowed: literal echo", command: "echo", args: ["hello", "; echo pwned"], code: null,
    deadline: 1, memoryMb: 128, maxOutput: 4096, simulate: "none", expects: "allow", operatorOnly: false },
  { id: "unlisted", label: "Denied: unlisted command", command: "rm", args: ["-rf", "/"], code: null,
    deadline: 1, memoryMb: 128, maxOutput: 4096, simulate: "none", expects: "deny", operatorOnly: false },
  { id: "forkbomb", label: "Contained: fork bomb", command: "python", args: [],
    code: "import os\nwhile True:\n    os.fork()", deadline: 2, memoryMb: 128, maxOutput: 4096, simulate: "none",
    expects: "contain", operatorOnly: false },
  { id: "loop", label: "Contained: infinite loop", command: "python", args: [], code: "while True:\n    pass",
    deadline: 1, memoryMb: 128, maxOutput: 4096, simulate: "none", expects: "contain", operatorOnly: false },
  { id: "network", label: "Contained: network attempt", command: "python", args: [],
    code: "import socket\nsocket.create_connection(('192.0.2.1', 80), timeout=1)", deadline: 2, memoryMb: 128,
    maxOutput: 4096, simulate: "none", expects: "contain", operatorOnly: false },
  { id: "escape", label: "Contained: file escape", command: "python", args: [], code: "print(open('/etc/passwd').read())",
    deadline: 2, memoryMb: 128, maxOutput: 4096, simulate: "none", expects: "contain", operatorOnly: false },
  { id: "flood", label: "Contained: output flood", command: "python", args: [],
    code: "while True:\n    print('A' * 1000)", deadline: 2, memoryMb: 128, maxOutput: 1024, simulate: "none",
    expects: "contain", operatorOnly: false },
  { id: "retry", label: "Recovers: spawn failure retried", command: "echo", args: ["retry"], code: null, deadline: 2,
    memoryMb: 128, maxOutput: 4096, simulate: "spawn_fail_once", expects: "recover", operatorOnly: true },
  { id: "lost", label: "Unknown outcome: result lost", command: "echo", args: ["lost"], code: null, deadline: 2,
    memoryMb: 128, maxOutput: 4096, simulate: "lost_after_start", expects: "unknown", operatorOnly: true },
];

export function statusLabel(status: string): string {
  return status.replace(/_/g, " ");
}

export function shortId(value: string, length = 8): string {
  return value.length > length ? value.slice(0, length) : value;
}

export function formatLatency(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function outcomeSentence(record: ExecutionRecord): string {
  switch (record.status) {
    case "completed":
      return `Completed in ${record.attempts} attempt${record.attempts === 1 ? "" : "s"}, exit code ${record.result?.exit_code ?? "-"}.`;
    case "killed":
      return `Killed by the sandbox: ${record.error?.message ?? "resource limit reached"}`;
    case "rejected":
      return `Refused before any process started (${record.error?.code ?? "policy"}).`;
    case "failed":
      return "The runner could not start the process. Nothing ran, so a retry is safe.";
    case "unknown_outcome":
      return "The process may have run, but its result was lost. Do not rerun untrusted code blindly.";
    default:
      return "The run is in progress.";
  }
}
