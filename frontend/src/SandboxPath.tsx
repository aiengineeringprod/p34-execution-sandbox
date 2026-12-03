import { useEffect, useState } from "react";
import { Check, Cpu, X } from "lucide-react";
import { journeyFor } from "./journey";
import type { ExecutionRecord, ExecutionStatus } from "./types";

const TICK_STATUS: ExecutionStatus[] = ["submitted", "sandboxed", "running", "output_captured"];

export function limitChips(record: ExecutionRecord | null | undefined): string[] {
  if (!record) return ["deadline: set per run", "memory: set per run", "output cap: set per run", "network: none"];
  const limits = record.limits;
  return [
    `deadline ${limits.deadline_seconds}s`,
    `memory ${limits.memory_mb} MB`,
    `output cap ${limits.max_output_bytes} bytes`,
    `processes ${limits.max_processes}`,
    `file size ${limits.max_file_bytes} bytes`,
    `network ${limits.network}`,
    `runner ${limits.runner}`,
  ];
}

export default function SandboxPath({ record, running }: { record?: ExecutionRecord | null; running: boolean }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!running) return undefined;
    setTick(0);
    const id = window.setInterval(() => setTick((value) => Math.min(value + 1, TICK_STATUS.length - 1)), 450);
    return () => window.clearInterval(id);
  }, [running]);
  const status: ExecutionStatus | null = running ? TICK_STATUS[tick] : record?.status ?? null;
  const steps = journeyFor(status);
  const active = steps.findIndex((step) => step.state === "active");

  return (
    <article className="card sandbox-path" aria-label="Sandbox run journey">
      <div className="card-heading"><div><span className="eyebrow">02 / RUN JOURNEY</span><h2>Submitted to outcome</h2></div>
        <Cpu size={20} className="teal" /></div>
      <ol className="journey" aria-label="Run journey">
        {steps.map((step, index) => (
          <li key={step.key} className={`journey-step state-${step.state} ${index === active ? "is-live" : ""}`}
            aria-current={index === active ? "step" : undefined}>
            <span className="journey-dot">{step.state === "done" ? <Check size={12} /> : step.state === "failed" ? <X size={12} /> : index + 1}</span>
            <span className="journey-label">{step.label}</span>
            {index < steps.length - 1 && <span className={`journey-link ${step.state === "done" ? "linked" : ""}`} aria-hidden="true" />}
          </li>
        ))}
      </ol>
      <div className="chip-row limit-chips" aria-label="Resource limits for this run">
        {limitChips(record).map((chip) => <span className="chip" key={chip}>{chip}</span>)}
      </div>
      <p className="muted small">{running ? "Animating the request. The final state comes from the API record." : record ? `Status: ${record.status.replace(/_/g, " ")}` : "Send a run to watch it move through the sandbox."}</p>
    </article>
  );
}
