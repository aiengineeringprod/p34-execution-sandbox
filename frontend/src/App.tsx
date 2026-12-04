import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Activity, ArrowDown, BookOpen, Braces, Check, ChevronRight, CircleHelp, Code2, Cpu, ExternalLink, Info,
  Layers, LogOut, Play, Send, ShieldCheck, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Knowledge, { sourceModules } from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import { QrCode } from "lucide-react";
import SandboxPath from "./SandboxPath";
import { formatLatency, outcomeSentence, presets, shortId, statusLabel } from "./format";
import type { Preset } from "./format";
import type {
  ApiOperation, AuditEvent, CommandEntry, ExecutionRecord, PolicySummary, Session, Simulation, RunnerName, TaxonomyEntry,
} from "./types";

const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const workspacePages = ["Sandbox Console", "Audit Trail"];

type RunValues = {
  command: string; args: string[]; code: string | null; purpose: string; deadline: number; memoryMb: number;
  maxOutput: number; runner: RunnerName; simulate: Simulation;
};

function Badge({ status }: { status: string }) {
  return <span className={`status status-${status}`}><span />{statusLabel(status)}</span>;
}

export default function App() {
  const [page, setPage] = useState("Sandbox Console");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [commands, setCommands] = useState<CommandEntry[]>([]);
  const [taxonomy, setTaxonomy] = useState<TaxonomyEntry[]>([]);
  const [policy, setPolicy] = useState<PolicySummary | null>(null);
  const [records, setRecords] = useState<ExecutionRecord[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [runCount, setRunCount] = useState(0);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [command, setCommand] = useState("python");
  const [argsText, setArgsText] = useState("");
  const [codeText, setCodeText] = useState("print(sum(range(10)))");
  const [purpose, setPurpose] = useState("Analyst checks a parser on a sample input");
  const [deadline, setDeadline] = useState(2);
  const [memoryMb, setMemoryMb] = useState(128);
  const [maxOutput, setMaxOutput] = useState(4096);
  const [runner, setRunner] = useState<RunnerName>("subprocess");
  const [simulate, setSimulate] = useState<Simulation>("none");
  const [module, setModule] = useState("service");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(`${data.error?.code || response.status}: ${data.error?.message || "Request failed"}`);
    return data;
  }, [key]);

  useEffect(() => {
    if (!session) return;
    let disposed = false;
    void Promise.all([
      api<CommandEntry[]>("/api/v1/commands"), api<TaxonomyEntry[]>("/api/v1/taxonomy"),
      api<PolicySummary>("/api/v1/policy"), api<ExecutionRecord[]>("/api/v1/executions"),
    ]).then(([catalog, taxonomyList, policySummary, history]) => {
      if (disposed) return;
      setCommands(catalog); setTaxonomy(taxonomyList); setPolicy(policySummary); setRecords(history);
      setSelectedId((current) => current || history[0]?.id || "");
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Loading failed");
    });
    return () => { disposed = true; };
  }, [api, session]);

  useEffect(() => {
    if (page !== "Audit Trail" || !session) return;
    let disposed = false;
    api<AuditEvent[]>("/api/v1/audit").then((events) => { if (!disposed) setAudit(events); })
      .catch((failure: unknown) => { if (!disposed) setError(failure instanceof Error ? failure.message : "Audit loading failed"); });
    return () => { disposed = true; };
  }, [api, page, session, runCount]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => { if (!disposed) setSource(result.source); })
      .catch((failure: unknown) => { if (!disposed) setError(failure instanceof Error ? failure.message : "Source loading failed"); });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    api<{ paths: Record<string, Record<string, { summary?: string }>> }>("/openapi.json").then((schema) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => { if (!disposed) setError(failure instanceof Error ? failure.message : "OpenAPI loading failed"); });
    return () => { disposed = true; };
  }, [api, page]);

  const connect = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Connection failed");
      setKey(keyDraft); setKeyDraft(""); setSession(result);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Connection failed"); }
    finally { setBusy(false); }
  };

  const submit = async (values: RunValues) => {
    if (!session) return;
    setBusy(true); setError("");
    try {
      const record = await api<ExecutionRecord>("/api/v1/executions", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          tenant_id: session.tenant_id, caller_id: session.caller_id, purpose: values.purpose,
          command: values.command, args: values.args, code: values.code, deadline_seconds: values.deadline,
          memory_mb: values.memoryMb, max_output_bytes: values.maxOutput, runner: values.runner, simulate: values.simulate,
        }),
      });
      setSelectedId(record.id);
      setRecords((previous) => [record, ...previous.filter((item) => item.id !== record.id)]);
      setRunCount((count) => count + 1);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Submission failed"); }
    finally { setBusy(false); }
  };

  const sendForm = () => {
    const isPython = command === "python";
    if (isPython && !codeText.trim()) { setError("Python runs need code. Nothing was sent."); return; }
    const args = isPython ? [] : argsText.split("\n").filter((line) => line.length > 0);
    void submit({ command, args, code: isPython ? codeText : null, purpose, deadline, memoryMb, maxOutput, runner, simulate });
  };

  const runPreset = (preset: Preset) => {
    setCommand(preset.command);
    setArgsText(preset.args.join("\n"));
    setCodeText(preset.code ?? "");
    setDeadline(preset.deadline); setMemoryMb(preset.memoryMb); setMaxOutput(preset.maxOutput);
    setSimulate(preset.simulate); setRunner("subprocess");
    setPurpose(`Demo: ${preset.label}`);
    void submit({
      command: preset.command, args: preset.args, code: preset.code, purpose: `Demo: ${preset.label}`,
      deadline: preset.deadline, memoryMb: preset.memoryMb, maxOutput: preset.maxOutput, runner: "subprocess",
      simulate: preset.simulate,
    });
  };

  const selected = records.find((item) => item.id === selectedId) || records[0];
  const selectedCommand = commands.find((entry) => entry.name === command);
  const allowedCount = commands.filter((entry) => entry.allowed_for_caller).length;
  const refused = records.filter((item) => item.status === "rejected").length;
  const killed = records.filter((item) => item.status === "killed").length;
  const nav = (label: string, Icon: LucideIcon, sub = false) => (
    <button key={label} className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
      aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
      <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}
    </button>
  );

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-icon"><Layers size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
        <div className="project-switch"><span className="project-icon">34</span><div>Execution Sandbox<small>Volume 05 / Project 34</small></div><ChevronRight size={15} /></div>
        <nav aria-label="Main navigation">
          <span className="nav-label">WORKSPACE</span>
          {workspacePages.map((label, index) => nav(label, [Send, QrCode, Activity][index]))}
          <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
          {knowledgePages.map((label, index) => nav(label, [Info, QrCode, Code2, Layers, BookOpen, Braces][index], true))}
        </nav>
        <div className="sidebar-bottom">
          {nav("Check My Understanding", CircleHelp)}
          <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
            <div>{session ? `Connected as ${session.role}` : "Workspace disconnected"}<small>{session ? session.tenant_id : "Connect with your API key"}</small></div>
            {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
              setKey(""); setSession(null); setCommands([]); setRecords([]); setAudit([]); setSource(""); setSelectedId("");
            }}><LogOut size={15} /></button>}</div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P34</span><ChevronRight size={13} /><strong>{page}</strong></div>
          <span className="top-label"><ShieldCheck size={14} /> Deny by default</span></header>
        <main>
          {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
          {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
            <div><strong>Connect to your learning workspace</strong><p>Use P34_API_KEY from your local .env (operator), or P34_VIEWER_KEY (viewer). The key stays in memory and is cleared on refresh.</p></div>
            <label className="sr-only" htmlFor="api-key">API key</label>
            <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
            <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
          </form>}

          {page === "Sandbox Console" && <section className="fade-in">
            <div className="page-title"><div><span className="eyebrow">PROJECT 34 / SANDBOXING</span><h1>Run untrusted code in a sandbox</h1>
              <p>Pick a preset to watch a run move through the sandbox, or compose your own allowlisted command. Every outcome comes with evidence.</p></div>
              <span className="chapter-tag"><BookOpen size={14} /> Chapter 27</span></div>
            <div className="stat-grid">
              {[["ALLOWED COMMANDS", String(allowedCount).padStart(2, "0"), `of ${commands.length} in the catalogue`, Layers],
                ["REFUSED BEFORE START", String(refused).padStart(2, "0"), "Policy rejections in your recent runs", ShieldCheck],
                ["KILLED BY SANDBOX", String(killed).padStart(2, "0"), "Deadline, cap or guard stops", Cpu],
                ["POLICY VERSION", policy?.policy_version ?? "-", `${policy?.limits.max_concurrent_runs ?? "-"} concurrent runs max`, Send]].map(([label, value, caption, Icon]) => {
                const MetricIcon = Icon as LucideIcon;
                return <article className="stat-card" key={String(label)}><span>{String(label)}<MetricIcon size={16} /></span><strong>{String(value)}</strong><small>{String(caption)}</small></article>;
              })}
            </div>
            <div className="preset-row" aria-label="Demo presets">
              {presets.map((preset) => (
                <button key={preset.id} className={`preset ${preset.expects}`}
                  disabled={!session || busy || (preset.operatorOnly && session?.role !== "operator")}
                  onClick={() => runPreset(preset)}>
                  <span className="preset-dot" />{preset.label}
                </button>
              ))}
            </div>
            <div className="lab-grid">
              <article className="card configuration">
                <div className="card-heading"><div><span className="eyebrow">01 / COMPOSE</span><h2>Sandboxed run</h2></div><Send size={20} className="teal" /></div>
                <label className="purpose-label">Command (allowlisted)
                  <select aria-label="Command" value={command} onChange={(event) => setCommand(event.target.value)}>
                    {commands.map((entry) => <option key={entry.name} value={entry.name}>
                      {entry.name}{entry.allowed_for_caller ? "" : " (not granted to you)"}</option>)}
                    {!commands.some((entry) => entry.name === command) && <option value={command}>{command} (not on the list)</option>}
                  </select></label>
                {selectedCommand && <p className="muted small tool-note">{selectedCommand.description}
                  {" "}<span className="chip">{selectedCommand.argv_template}</span>
                  {" "}<span className={`chip ${selectedCommand.allowed_for_caller ? "" : "chip-deny"}`}>{selectedCommand.allowed_for_caller ? "granted" : selectedCommand.reason}</span></p>}
                {command === "python"
                  ? <label className="purpose-label">Python code
                    <textarea aria-label="Python code" rows={5} className="json-input" value={codeText} onChange={(event) => setCodeText(event.target.value)} /></label>
                  : <label className="purpose-label">Arguments (one per line, literal)
                    <textarea aria-label="Arguments" rows={4} className="json-input" value={argsText} onChange={(event) => setArgsText(event.target.value)} /></label>}
                <div className="form-grid">
                  <label>Deadline (seconds)<input aria-label="Deadline (seconds)" type="number" min={0.5} max={10} step={0.5} value={deadline} onChange={(event) => setDeadline(Number(event.target.value))} /></label>
                  <label>Memory (MB)<input aria-label="Memory (MB)" type="number" min={32} max={256} step={16} value={memoryMb} onChange={(event) => setMemoryMb(Number(event.target.value))} /></label>
                  <label>Output cap (bytes)<input aria-label="Output cap (bytes)" type="number" min={256} max={65536} step={256} value={maxOutput} onChange={(event) => setMaxOutput(Number(event.target.value))} /></label>
                  <label>Runner<select aria-label="Runner" value={runner} onChange={(event) => setRunner(event.target.value as RunnerName)}>
                    <option value="subprocess">subprocess (host)</option>
                    <option value="docker" disabled={!policy?.docker_enabled}>docker{policy?.docker_enabled ? "" : " (not enabled here)"}</option></select></label>
                  <label>Simulate (operator)<select aria-label="Simulate" value={simulate} disabled={session?.role !== "operator"} onChange={(event) => setSimulate(event.target.value as Simulation)}>
                    <option value="none">none</option><option value="spawn_fail_once">spawn fails once</option><option value="lost_after_start">result lost</option></select></label>
                </div>
                <label className="purpose-label">Purpose<input value={purpose} minLength={5} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
                <div className="boundary-note"><ShieldCheck size={15} /><p>Code and arguments are untrusted. They run as literal input, never through a shell. Validation errors never echo them.</p></div>
                <button className="primary send-button" disabled={!session || busy} onClick={sendForm}><Play size={13} /> {busy ? "Running in sandbox..." : "Run in sandbox"}</button>
              </article>
              <div className="stack">
                <SandboxPath record={selected} running={busy} />
                <ResultPanel record={selected} />
              </div>
            </div>
            {records.length > 0 && <div className="card history-mini">
              <h2>Recent runs</h2>
              <ol>{records.slice(0, 8).map((item) => <li key={item.id}>
                <button className="text-button" onClick={() => setSelectedId(item.id)} aria-current={item.id === selected?.id ? "true" : undefined}>
                  {item.command} <small>{shortId(item.id)}</small></button>
                <Badge status={item.status} /></li>)}</ol>
            </div>}
          </section>}

          {page === "Audit Trail" && <section className="fade-in">
            <div className="section-heading"><span className="eyebrow">OBSERVE / AUDIT / VERIFY</span><h1>Audit Trail</h1>
              <p>Structured events for your tenant. Operators see every caller. Viewers see their own runs. Code and arguments appear only as digests and counts.</p></div>
            <div className="card history-table">
              {audit.length === 0 ? <div className="empty"><Activity /><h3>No audit events yet</h3><p>Run a preset in the Sandbox Console.</p></div> :
                <table><thead><tr><th>When</th><th>Event</th><th>Command</th><th>Status</th><th>Code</th><th>Caller</th><th>Digest</th></tr></thead><tbody>
                  {audit.map((event) => <tr key={event.id}>
                    <td>{new Date(event.created_at).toLocaleTimeString()}<small>{shortId(event.request_id, 12)}</small></td>
                    <td><code>{event.event_type}</code></td>
                    <td>{event.command ?? "-"}</td>
                    <td>{event.status ? statusLabel(event.status) : "-"}</td>
                    <td>{event.code ? <code>{event.code}</code> : "-"}</td>
                    <td>{event.caller_id}</td>
                    <td><code>{shortId(event.execution_id, 12)}</code></td>
                  </tr>)}</tbody></table>}
            </div>
          </section>}

          {page === "API Explorer" && <section className="fade-in">
            <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every endpoint below is loaded from the running backend's OpenAPI schema.</p></div>
              <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
            <div className="notice">Send X-API-Key on protected routes. POST /api/v1/executions also requires Idempotency-Key. Tenant and caller must match the credential. Swagger authorization is separate and is not persisted.</div>
            <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
              <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
            </article>)}</div>
            <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger <ArrowDown size={15} /></button>
            {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
            <div className="knowledge-grid api-examples">
              <article className="card"><h2>Error taxonomy</h2>
                <table className="taxonomy"><thead><tr><th>Category</th><th>Retry</th><th>Meaning</th></tr></thead><tbody>{taxonomy.map((entry) =>
                  <tr key={entry.category}><td><code>{entry.category}</code></td><td>{entry.retryable ? "yes" : "no"}</td><td>{entry.meaning}</td></tr>)}</tbody></table></article>
              <article className="card"><h2>Run a command</h2><pre>{JSON.stringify({
                command: "python", code: "print(sum(range(10)))", tenant_id: session?.tenant_id || "learning-lab",
                caller_id: session?.caller_id || "local-engineer", purpose: "Analyst checks a parser on a sample input",
                deadline_seconds: 2, memory_mb: 128, max_output_bytes: 4096, runner: "subprocess", simulate: "none",
              }, null, 2)}</pre></article>
            </div>
          </section>}

          {knowledgePages.filter((label) => label !== "API Explorer" && label !== "From the Book").includes(page) &&
            <Knowledge page={page} module={module} setModule={setModule} source={source} demo={records.find((item) => item.command === "python") ?? null} />}
          {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
          <footer><span>P34 / Execution Sandbox</span><span>Learning project. Host backend by default. No production certification. {sourceModules.length} source modules.</span></footer>
        </main>
      </div>
    </div>
  );
}

function ResultPanel({ record }: { record: ExecutionRecord | undefined }) {
  if (!record) return <article className="card evidence-panel"><div className="empty"><ShieldCheck size={40} strokeWidth={1.2} /><h3>No run yet.</h3>
    <p>Send a preset to see the verdict, stage evidence and captured output.</p></div></article>;
  return (
    <article className="card evidence-panel">
      <div className="card-heading"><div><span className="eyebrow">EVIDENCE</span><h2>{record.command}</h2></div><Badge status={record.status} /></div>
      <p className="outcome-sentence">{outcomeSentence(record)}</p>
      <div className="mini-metrics">
        <div><strong>{formatLatency(record.latency_ms)}</strong><span>end to end</span></div>
        <div><strong>{record.attempts}</strong><span>attempts</span></div>
        <div><strong>{record.result?.termination ?? "-"}</strong><span>termination</span></div>
      </div>
      <h3 className="panel-subheading">Limits applied</h3>
      <div className="chip-row">
        <span className="chip">{record.limits.runner}</span><span className="chip">network {record.limits.network}</span>
        <span className="chip">{record.limits.deadline_seconds}s deadline</span><span className="chip">{record.limits.memory_mb} MB</span>
        <span className="chip">{record.limits.max_output_bytes} B output cap</span><span className="chip">{record.limits.max_processes} processes</span>
      </div>
      <h3 className="panel-subheading">Stages</h3>
      <ol className="evidence-list">{record.stages.map((stage, index) => (
        <li key={`${stage.name}-${index}`}><span className={`step-check stage-${stage.outcome === "pass" ? "pass" : stage.outcome === "fail" ? "fail" : "skip"}`}>{stage.outcome === "pass" ? <Check size={12} /> : <X size={12} />}</span>
          <div><strong>{stage.name}</strong> <small>{stage.outcome}{stage.code ? ` · ${stage.code}` : ""}</small>
            {stage.detail && <small>{stage.detail}</small>}</div></li>))}</ol>
      {record.result && <>
        <h3 className="panel-subheading">Captured output</h3>
        <pre className="output-block" aria-label="Captured stdout">{record.result.stdout || "(no stdout)"}</pre>
        {record.result.stderr && <pre className="output-block" aria-label="Captured stderr">{record.result.stderr}</pre>}
        <p className="muted small">exit {String(record.result.exit_code)} · truncated {String(record.result.stdout_truncated)}{record.result.violation ? ` · blocked: ${record.result.violation}` : ""}</p>
      </>}
      {record.error && <div className="error-card" role="status"><strong>{record.error.category}</strong><code>{record.error.code}</code>
        <p>{record.error.message}</p><small>Retryable: {record.error.retryable ? "yes" : "no"}.</small></div>}
      <div className="receipt-footer"><span>Trace {record.trace_id.slice(0, 16)}</span><span>Key {shortId(record.idempotency_key, 8)}</span></div>
    </article>
  );
}
