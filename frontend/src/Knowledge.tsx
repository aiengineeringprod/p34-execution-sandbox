import { ArrowRight, CheckCircle2, Code2, Cpu, Layers, ShieldCheck } from "lucide-react";
import SandboxPath from "./SandboxPath";
import { glossary, tools } from "./knowledge-data";
import type { ExecutionRecord } from "./types";

export const sourceModules = [
  "service", "lifecycle", "command_allowlist", "resource_limits", "process_guard", "network_egress",
  "filesystem_scope", "runner_base", "subprocess_runner", "docker_runner", "faults", "contracts", "db", "main",
] as const;

const moduleCaptions: Record<string, string> = {
  service: "The orchestrator: policy gates, the bounded spawn-retry loop, the workspace, verdict mapping and audit.",
  lifecycle: "The state machine. Every status change goes through advance(), which refuses illegal moves.",
  command_allowlist: "Policy: the command allowlist. Unknown and forbidden commands return the same code.",
  resource_limits: "Policy: per-tenant deadline caps and the process limits that the runner applies.",
  process_guard: "Policy: the CPython audit-hook bootstrap that blocks fork, spawn, sockets and escaping writes.",
  network_egress: "Policy: the no-network rule, as the guard's socket events and the container flag.",
  filesystem_scope: "Policy: writes stay in the workspace; the container root is read-only.",
  runner_base: "The runner contract, the capture buffer and the termination classifier.",
  subprocess_runner: "Backend 1: a host child with rlimits, a new session, a cleared environment and a kill-the-group deadline.",
  docker_runner: "Backend 2: a short-lived container with --network none, read-only root and dropped capabilities.",
  faults: "Operator-only fault injection that makes the retry and unknown-outcome paths testable.",
  contracts: "Versioned Pydantic contracts and the error taxonomy.",
  db: "Durable records: idempotent executions and append-only audit events, with digests not content.",
  main: "FastAPI routes, authentication, identity checks, the body limit and the allowlisted source endpoint.",
};

export function LifecycleMap() {
  return (
    <svg className="lifecycle-map" viewBox="0 0 880 268" role="img" aria-labelledby="lifecycle-title">
      <title id="lifecycle-title">Execution state machine: submitted to sandboxed to running to output captured to completed or killed, with side exits</title>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0 0 L10 5 L0 10 z" fill="#127b70" />
        </marker>
      </defs>
      {[
        ["submitted", 20, 100, "node-step"], ["sandboxed", 190, 100, "node-step"], ["running", 360, 100, "node-step"],
        ["output_captured", 530, 100, "node-step"], ["completed", 730, 40, "node-ok"], ["killed", 730, 160, "node-bad"],
        ["rejected", 20, 10, "node-bad"], ["failed", 190, 215, "node-bad"], ["unknown_outcome", 360, 215, "node-bad"],
      ].map(([label, x, y, cls]) => (
        <g key={String(label)} transform={`translate(${x} ${y})`}>
          <rect width={140} height={38} rx={8} className={`lc-node ${cls}`} />
          <text x={70} y={23} textAnchor="middle" className="lc-label">{String(label).replace("_", " ")}</text>
        </g>
      ))}
      <path className="lc-edge sv-flow" d="M160 119 H190" markerEnd="url(#arrow)" />
      <path className="lc-edge sv-flow" d="M330 119 H360" markerEnd="url(#arrow)" />
      <path className="lc-edge sv-flow" d="M500 119 H530" markerEnd="url(#arrow)" />
      <path className="lc-edge" d="M670 119 Q700 119 710 60 H730" markerEnd="url(#arrow)" />
      <path className="lc-edge" d="M670 119 Q700 119 710 180 H730" markerEnd="url(#arrow)" />
      <path className="lc-edge" d="M90 100 V48" markerEnd="url(#arrow)" />
      <path className="lc-edge" d="M260 138 V215" markerEnd="url(#arrow)" />
      <path className="lc-edge" d="M430 138 V215" markerEnd="url(#arrow)" />
      <text x={100} y={84} className="lc-note">policy refuses</text>
      <text x={268} y={190} className="lc-note">spawn failed</text>
      <text x={438} y={190} className="lc-note">result lost</text>
    </svg>
  );
}

export function Lifecycle() {
  return (
    <div className="architecture" aria-label="A run moves through five gates">
      {[
        ["01", "Authenticate", "Key sets tenant and role"],
        ["02", "Policy", "Allowlist, deadline, runner, capacity"],
        ["03", "Sandbox", "Workspace, cleared env, no network"],
        ["04", "Execute", "Deadline, output cap, guard"],
        ["05", "Verdict", "Completed, killed or unknown"],
      ].map(([number, title, caption], index) => (
        <div className="arch-pair" key={number}>
          <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
          {index < 4 && <ArrowRight className="flow-arrow" size={18} />}
        </div>
      ))}
    </div>
  );
}

export default function Knowledge({ page, module, setModule, source, demo }: {
  page: string; module: string; setModule: (module: string) => void; source: string; demo?: ExecutionRecord | null;
}) {
  return (
    <section className="fade-in">
      <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P34</span>
        <h1>{page}</h1><p>Untrusted code runs inside boxes. Learn which box stops which failure, and what the evidence proves.</p></div>
      {page === "About this Project" && (
        <>
          <article className="hero knowledge-hero">
            <div>
              <span className="pill">SANDBOXING / BOOK CHAPTER 27</span>
              <h2>Run it small.<br />Bound it hard.<br />Record what happened.</h2>
              <p>A model can ask for a command. The service decides whether it may run, starts it in a fresh workspace with no network and hard limits, and reports the verdict with evidence.</p>
            </div>
            <ShieldCheck size={100} strokeWidth={1} />
          </article>
          <SandboxPath record={demo ?? null} running={false} />
          <Lifecycle />
          <article className="card lifecycle-card"><h2>The state machine</h2>
            <p className="muted small">Every status change is validated. Terminal states have no exits, so a killed run can never become completed.</p>
            <LifecycleMap /></article>
          <div className="knowledge-grid">
            <article className="card"><Cpu className="teal" /><h2>Containment, not trust</h2>
              <p>Forks, sockets, escaping writes and subprocess spawning are blocked by a guard. Deadlines, memory caps and output caps stop what the guard does not.</p></article>
            <article className="card"><ShieldCheck className="teal" /><h2>Literal argv only</h2>
              <p>The model names a command from an allowlist. No shell parses its text, so metacharacters are data.</p></article>
            <article className="card"><Layers className="teal" /><h2>Two backends, one contract</h2>
              <p>A host subprocess for local learning, and a container backend with --network none and a read-only root for stronger isolation.</p></article>
            <article className="card"><CheckCircle2 className="teal" /><h2>Honest outcomes</h2>
              <p>A run whose result was lost is unknown_outcome, never success. A spawn failure before start is failed and safe to retry.</p></article>
          </div>
        </>
      )}
      {page === "Term Glossary" && (
        <div className="glossary-grid">
          {glossary.map(([term, definition], index) => (
            <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
              <h2>{term}</h2><p>{definition}</p></article>
          ))}
        </div>
      )}
      {page === "Tools & Frameworks" && (
        <div className="tools-grid">
          {tools.map(([name, description, tag]) => (
            <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
              <h2>{name}</h2><p>{description}</p></article>
          ))}
        </div>
      )}
      {page === "Code Explained" && (
        <>
          <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
            <p>These are allowlisted backend modules, read from the API process. Environment files, keys and anything outside the allowlist are never exposed.</p></div></div>
          <div className="tabs" role="tablist">
            {sourceModules.map((name) => (
              <button key={name} role="tab" aria-selected={module === name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>
            ))}
          </div>
          <div className="code-caption">{moduleCaptions[module]}</div>
          <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
        </>
      )}
    </section>
  );
}
