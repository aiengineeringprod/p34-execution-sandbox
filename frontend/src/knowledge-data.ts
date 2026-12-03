export type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const glossary: [string, string][] = [
  ["Execution sandbox", "A bounded place where one untrusted program runs with a deadline, memory and process caps, an output cap, a workspace-only filesystem and no network."],
  ["Command allowlist", "The server-side list of commands each tenant may run. A model can name a command; it cannot add one."],
  ["Literal argv", "Arguments passed to a program as separate strings with no shell. The text '; rm -rf /' is printed, not executed."],
  ["Process guard", "A CPython audit hook installed before user code runs. It raises SandboxViolation on blocked operations such as fork, spawn, sockets and writes outside the workspace."],
  ["Audit hook", "A CPython mechanism (sys.addaudithook) that observes operations like open, socket.connect and os.fork. Hooks cannot be removed from Python code."],
  ["rlimit", "A kernel limit set per process (for example CPU seconds, file size, open files, address space, process count). Enforcement varies by OS."],
  ["Deadline", "The wall-clock budget for a run. When it passes, the whole process group is killed and the run is classed as timeout."],
  ["Output cap", "The maximum combined stdout and stderr bytes kept. Exceeding it kills the run, so a flood cannot exhaust memory or logs."],
  ["Workspace", "A fresh per-run directory used as the working directory and the only writable location. It is deleted after the run."],
  ["Network egress policy", "The rule that a run may not create sockets, connect, bind or resolve names. Enforced by the guard and by --network none in containers."],
  ["Runner backend", "The component that actually starts the process: a host subprocess, or a short-lived container. One file per backend."],
  ["Spawn failure", "The runner could not start the process. Nothing ran, so a bounded retry is safe."],
  ["Unknown outcome", "The process started but its result was lost. The code may have run, so the service never retries it automatically."],
  ["Termination class", "The single reason a run ended: completed, nonzero_exit, timeout, output_limit, policy_violation or signal."],
  ["Idempotency-Key", "A caller-supplied key. The same key with the same payload returns the stored record; a different payload is a 409 conflict."],
  ["Defence in depth", "Several independent controls, so that bypassing one still leaves the others. Here: guard, rlimits, deadline, output cap and container flags."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "HTTP routes, dependency-injected authentication, and OpenAPI summaries, tags and examples generated from the code.", "Ingress"],
  ["Pydantic v2", "Strict request contracts. extra=forbid rejects smuggled fields and bounds check deadlines, memory, output and code length.", "Contracts"],
  ["Python subprocess and asyncio", "Starts the child with a fixed argv, a cleared environment, its own session and a combined output pipe that can be killed as a group.", "Host backend"],
  ["resource (POSIX rlimits)", "Sets CPU, file size, open files, address space and process count for the child before it execs the interpreter.", "Limits"],
  ["sys.addaudithook", "Installs the process guard: it sees open, socket, fork, spawn and path-mutation events and blocks the ones the policy forbids.", "Guard"],
  ["Docker CLI", "Starts a short-lived container with --network none, --read-only, --cap-drop ALL, pids and memory caps. Opt-in and not run in this environment.", "Container backend"],
  ["SQLAlchemy 2 + asyncpg", "Async persistence for idempotent execution records and the append-only audit log.", "Persistence"],
  ["PostgreSQL 16", "Durable state with a unique constraint on tenant and idempotency key, so replays hold under concurrency.", "Database"],
  ["OpenTelemetry", "Spans for ingress, policy checks, sandbox preparation, each runner attempt and verdict.", "Tracing"],
  ["Prometheus client", "Counters for outcomes, denials, runner attempts and terminations, plus a latency histogram. Operator-only endpoint.", "Metrics"],
  ["React 18 and Vite", "The console: the animated run journey, evidence panel, knowledge base and the quiz. Served by nginx in Compose.", "Frontend"],
];

export const quizzes: Record<string, Question[]> = {
  "Sandbox foundations": [
    { prompt: "Why never accept a shell string from the model?", options: [
      "Shell strings are slower than argument lists.",
      "A shell interprets metacharacters and chains commands, so untrusted text could run anything the shell can.",
      "Shells cannot run Python code."], correct: 1,
      explanation: "The service maps a command name to a fixed argv template. No shell parses model output, so ; and $( ) stay literal text." },
    { prompt: "What is the purpose of the per-run workspace?", options: [
      "To share state between runs.",
      "To give each run a fresh directory that is the only writable location and is deleted after the run.",
      "To store the audit log."], correct: 1,
      explanation: "A new workspace per run means one run cannot leave files for another, and writes never reach the host project." },
    { prompt: "Which protection does the subprocess backend NOT provide by itself?", options: [
      "A wall-clock deadline.",
      "A combined output cap.",
      "Kernel-level network namespace isolation."], correct: 2,
      explanation: "The host backend relies on the guard and rlimits. Kernel network isolation comes only from the container backend's --network none." },
    { prompt: "Why is the environment cleared before the child starts?", options: [
      "Python needs an empty environment to start.",
      "Secrets such as API keys in the parent environment never reach untrusted code.",
      "It makes the run start faster."], correct: 1,
      explanation: "Only a short allowlist (PATH, locale, interpreter flags) is passed, so the child cannot read the service's credentials." },
    { prompt: "Why does echo print the text '; rm -rf /' without running it?", options: [
      "echo refuses to print semicolons.",
      "Arguments are passed as literal argv entries, and no shell is involved.",
      "The policy removes the semicolon first."], correct: 1,
      explanation: "A literal argv entry is just a string for echo to print. Without a shell, nothing treats ';' as a separator." },
    { prompt: "What does the termination class policy_violation mean?", options: [
      "The Python code had a syntax error.",
      "The process guard blocked an operation such as a socket or fork and stopped the run with exit code 126.",
      "The user exceeded their quota."], correct: 1,
      explanation: "The guard writes a marker to stderr and exits with 126. The service maps that to a killed run with SANDBOX_POLICY_VIOLATION." },
    { prompt: "Which description best fits the container backend?", options: [
      "A virtual machine kept running for each tenant.",
      "A short-lived container with --network none, a read-only root, dropped capabilities and pids and memory caps.",
      "A shared long-running worker that reuses processes."], correct: 1,
      explanation: "Each run gets its own container that is removed afterwards. It is opt-in because it needs access to a Docker engine." },
  ],
  "Policy and least privilege": [
    { prompt: "Why do an unknown command and a forbidden command return the same error code?", options: [
      "To save code in the handler.",
      "So a caller cannot probe which commands exist on the server.",
      "Because HTTP only allows one error code."], correct: 1,
      explanation: "Both return COMMAND_NOT_ALLOWED with the same message, which removes an oracle for enumerating commands." },
    { prompt: "Where does a tenant's command grant come from?", options: [
      "The request body.",
      "The model's suggestion in its output.",
      "Server-side tenant configuration (TENANT_COMMAND_ALLOWLIST)."], correct: 2,
      explanation: "Grants are configuration. Neither the caller nor the model can widen them." },
    { prompt: "A request asks for a deadline above the tenant's cap. What happens?", options: [
      "It is silently clamped to the cap.",
      "It is rejected as LIMIT_EXCEEDED before any process starts.",
      "It runs with the cap and a warning in the logs."], correct: 1,
      explanation: "The request is refused and recorded as rejected, so the caller sees the limit rather than a surprise." },
    { prompt: "Why are policy refusals returned as records with status rejected and HTTP 201?", options: [
      "HTTP error codes are never used in this API.",
      "A refusal is a decision with evidence, and it appears in the audit trail with its stages.",
      "OpenAPI requires 201 for every POST."], correct: 1,
      explanation: "Denials are first-class outcomes. The record explains which gate refused and why, and the audit trail keeps the decision." },
    { prompt: "Which action may a viewer NOT take?", options: [
      "Submit a purpose statement.",
      "Request fault simulation (simulate other than none).",
      "Pass arguments to echo."], correct: 1,
      explanation: "Fault injection is operator-only. A viewer who asks gets 403 SIMULATION_NOT_PERMITTED." },
    { prompt: "Where is tenant identity established?", options: [
      "In the request body, after the model fills it in.",
      "From the API key, and the body must match it or the request gets 403 IDENTITY_MISMATCH.",
      "It is not checked for this service."], correct: 1,
      explanation: "The credential is the source of truth. Model output is never trusted to name the tenant." },
    { prompt: "What does least privilege mean for command execution here?", options: [
      "Every command is allowed unless it is blocked.",
      "Deny by default, then grant specific commands per tenant.",
      "Privileges are chosen by the model for each task."], correct: 1,
      explanation: "The default answer is no. Each grant is explicit and auditable." },
  ],
  "Resource limits and containment": [
    { prompt: "What does the deadline protect against?", options: [
      "A fork bomb only.",
      "An infinite loop that would otherwise hold a worker forever.",
      "Malformed JSON in the request."], correct: 1,
      explanation: "When the deadline passes, the whole process group is killed and the run is classed as timeout." },
    { prompt: "Why is the output cap applied to stdout and stderr together?", options: [
      "To count characters rather than bytes.",
      "A program could flood either stream to exhaust memory and logs, so the total is bounded.",
      "Stderr is always empty in this service."], correct: 1,
      explanation: "A single combined budget stops a flood on either stream from escaping the limit." },
    { prompt: "What happens when output exceeds the cap?", options: [
      "The extra bytes are dropped and the run continues forever.",
      "The process group is killed and the run is recorded as killed with OUTPUT_LIMIT_EXCEEDED.",
      "The run is retried with a larger cap."], correct: 1,
      explanation: "Exceeding the cap is a containment event. The stored output is bounded and the record says why it stopped." },
    { prompt: "Why does the guard raise a BaseException subclass, not an Exception?", options: [
      "Python requires it for audit hooks.",
      "An ordinary except Exception in user code cannot swallow the violation.",
      "It makes the check faster."], correct: 1,
      explanation: "The violation still reaches the bootstrap, which exits with code 126. Catching it locally would not let the blocked operation succeed." },
    { prompt: "Why does a fork bomb fail even when user code catches exceptions?", options: [
      "The guard refuses each os.fork call before the kernel forks.",
      "Forks are rate limited by the clock.",
      "Python forbids catching errors from fork."], correct: 0,
      explanation: "The audit hook runs before the system call, so no child process is created, however many times the code tries." },
    { prompt: "Which limit is NOT reliably enforced by the host backend on macOS?", options: [
      "The output cap.",
      "The deadline.",
      "The address-space limit (RLIMIT_AS)."], correct: 2,
      explanation: "macOS does not enforce RLIMIT_AS, so the memory cap is a Docker or Linux guarantee. The tests skip that case on macOS." },
    { prompt: "What does the concurrency cap protect?", options: [
      "The audit log schema.",
      "The host from many simultaneous sandboxes exhausting CPU and memory.",
      "The database connection pool."], correct: 1,
      explanation: "A refused caller gets RUNNER_BUSY with retryable true, and nothing is started." },
  ],
  "Operations, evidence and honesty": [
    { prompt: "Which status means the process started but its result was lost?", options: [
      "completed", "failed", "unknown_outcome"], correct: 2,
      explanation: "unknown_outcome is the honest state when the executor cannot say what the process did." },
    { prompt: "Why is unknown_outcome never retried automatically?", options: [
      "It always means success.",
      "The untrusted code may already have run, so a rerun could repeat its side effects.",
      "Retries are disabled everywhere in the platform."], correct: 1,
      explanation: "Reruns of side-effecting work need a human decision or an idempotent design, not a silent retry." },
    { prompt: "What does the status failed mean?", options: [
      "The code crashed.",
      "The runner could not start the process, so nothing ran and a retry is safe.",
      "The policy refused the request."], correct: 1,
      explanation: "A policy refusal is rejected. failed is an infrastructure outcome before the process existed." },
    { prompt: "Which retries are allowed?", options: [
      "Any retry, including after the process has started.",
      "Only spawn failures before the process exists, within the attempt budget and the deadline.",
      "Unlimited retries until the run succeeds."], correct: 1,
      explanation: "The attempt budget is bounded, and the retry loop stops when the next backoff would exceed the deadline." },
    { prompt: "Why are code and arguments stored only as digests in audit events?", options: [
      "Digests are faster to write.",
      "Untrusted content may contain secrets or personal data, so the evidence keeps a digest and counts, not the content.",
      "The database cannot store text."], correct: 1,
      explanation: "Audit proves what ran without copying what the caller sent into long-term logs." },
    { prompt: "Which header is required on POST /api/v1/executions?", options: [
      "X-Request-ID", "Idempotency-Key", "If-Match"], correct: 1,
      explanation: "The Idempotency-Key makes a retried request return the stored record rather than running the code again." },
    { prompt: "Which statement about this project's evidence is honest?", options: [
      "It is certified for production use.",
      "It is a learning project: host-backend containment is tested natively, the Docker backend and live Azure were not run here.",
      "Azure deployment was verified end to end."], correct: 1,
      explanation: "The verification report lists what ran and what did not. A tutorial implementation is not a production certification." },
  ],
};
