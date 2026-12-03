import type { ExecutionStatus } from "./types";

export type StepState = "done" | "active" | "pending" | "failed";
export type JourneyStep = { key: string; label: string; state: StepState };

const PHASES = [
  { key: "submitted", label: "Submitted" },
  { key: "sandboxed", label: "Sandboxed" },
  { key: "running", label: "Running" },
  { key: "output_captured", label: "Output captured" },
] as const;

type Plan = { phases: [StepState, StepState, StepState, StepState]; terminal: { label: string; state: StepState } };

const PLANS: Record<ExecutionStatus, Plan> = {
  submitted: { phases: ["active", "pending", "pending", "pending"], terminal: { label: "Killed or completed", state: "pending" } },
  sandboxed: { phases: ["done", "active", "pending", "pending"], terminal: { label: "Killed or completed", state: "pending" } },
  running: { phases: ["done", "done", "active", "pending"], terminal: { label: "Killed or completed", state: "pending" } },
  output_captured: { phases: ["done", "done", "done", "active"], terminal: { label: "Killed or completed", state: "pending" } },
  completed: { phases: ["done", "done", "done", "done"], terminal: { label: "Completed", state: "done" } },
  killed: { phases: ["done", "done", "done", "done"], terminal: { label: "Killed", state: "failed" } },
  rejected: { phases: ["done", "pending", "pending", "pending"], terminal: { label: "Rejected by policy", state: "failed" } },
  failed: { phases: ["done", "done", "pending", "pending"], terminal: { label: "Never started", state: "failed" } },
  unknown_outcome: { phases: ["done", "done", "done", "pending"], terminal: { label: "Unknown outcome", state: "failed" } },
};

/** The journey a learner sees for one execution. `null` means no run is selected yet. */
export function journeyFor(status: ExecutionStatus | null): JourneyStep[] {
  const plan: Plan = status ? PLANS[status] : {
    phases: ["pending", "pending", "pending", "pending"], terminal: { label: "Killed or completed", state: "pending" },
  };
  return [
    ...PHASES.map((phase, index) => ({ key: phase.key, label: phase.label, state: plan.phases[index] })),
    { key: "terminal", label: plan.terminal.label, state: plan.terminal.state },
  ];
}
