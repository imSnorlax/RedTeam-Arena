import { useEffect, useRef, useState } from "react";
import { Check, CircleAlert, ExternalLink, LoaderCircle, RefreshCw, Terminal } from "lucide-react";
import { api, type Finding } from "../api/client";
import type { Analysis } from "./AssistantView";

type Provider = { available: boolean; model: string; provider: string };
type Phase = "checking" | "missing" | "ready" | "waiting" | "complete" | "failed";
type Entry = { time: number; text: string; kind: "info" | "error" | "success" };
type Trace = { path: string; phase: Phase; model?: string; entries: Entry[]; started: number };
const initial = (path: string): Trace => ({ path, phase: "checking", started: Date.now(), entries: [] });

function failure(error: unknown) {
  const status = typeof error === "object" && error && "status" in error ? Number(error.status) : undefined;
  switch (status) {
    case 0:
      return "Arena is unreachable. Check the API service and proxy.";
    case 401:
      return "Session expired. Sign in again.";
    case 403:
      return "Your role cannot request this analysis.";
    case 404:
      return "Finding unavailable. Refresh the assessment.";
    case 408:
      return "Arena timed out. Check analysis history before retrying.";
    case 429:
      return "Gemini rate limit reached. Wait before retrying.";
    case 502:
      return "Gemini returned no valid analysis. Check the configured model and key.";
    case 504:
      return "Gemini timed out. Try again later.";
    default:
      return "Analysis unavailable. Check the backend and try again.";
  }
}

// Only record observations at the Arena API boundary. Never log request bodies,
// evidence, provider responses, credentials or unfiltered exception text.
export function useGeminiRun(path: string) {
  const [trace, setTrace] = useState<Trace>(() => initial(path));
  const [revision, refresh] = useState(0);
  const sequence = useRef(0);
  useEffect(() => {
    const token = ++sequence.current;
    if (!path) {
      setTrace(initial(""));
      return;
    }
    const run = initial(path);
    run.entries.push({ time: run.started, text: "Checking Gemini configuration", kind: "info" });
    setTrace(run);
    api<Provider>(path + "/assistant/status")
      .then((status) => {
        if (sequence.current !== token) return;
        if (typeof status?.available !== "boolean") throw new Error();
        const now = Date.now();
        setTrace({
          ...run,
          model: status.model,
          phase: status.available ? "ready" : "missing",
          entries: [
            ...run.entries,
            {
              time: now,
              kind: status.available ? "success" : "error",
              text: status.available
                ? "Backend has a Gemini key"
                : "GEMINI_API_KEY is missing on the backend",
            },
          ],
        });
      })
      .catch((error) => {
        if (sequence.current !== token) return;
        const now = Date.now();
        setTrace({
          ...run,
          phase: "failed",
          entries: [...run.entries, { time: now, text: failure(error), kind: "error" }],
        });
      });
    return () => {
      sequence.current++;
    };
  }, [path, revision]);
  const current = trace.path === path ? trace : initial(path);
  const sending = current.phase === "waiting";
  const canSend =
    !!path &&
    (current.phase === "ready" ||
      current.phase === "complete" ||
      (current.phase === "failed" && !!current.model));
  async function send(finding: Finding, question: string, analysisPath = path) {
    if (!canSend || !question.trim()) return;
    const token = ++sequence.current;
    const run = initial(path);
    run.phase = "waiting";
    run.model = current.model;
    const count = finding.evidence.length;
    run.entries = [
      {
        time: run.started,
        text: `Finding selected · ${count} stored evidence item${count === 1 ? "" : "s"}`,
        kind: "info",
      },
      { time: Date.now(), text: "Requesting Gemini analysis through Arena", kind: "info" },
    ];
    setTrace(run);
    try {
      const result = await api<Analysis>(analysisPath + "/assistant/analyze", {
        method: "POST",
        body: { message: question.trim() },
      });
      if (sequence.current !== token) return;
      if (!result?.id || !result.result || typeof result.result !== "object") throw new Error();
      const now = Date.now();
      setTrace({
        ...run,
        model: result.model,
        phase: "complete",
        entries: [
          ...run.entries,
          { time: now, text: "Saved analysis received · ready for human review", kind: "success" },
        ],
      });
      return result;
    } catch (error) {
      if (sequence.current !== token) return;
      const now = Date.now();
      const missing =
        typeof error === "object" &&
        !!error &&
        "status" in error &&
        error.status === 503 &&
        error instanceof Error &&
        error.message.includes("GEMINI_API_KEY");
      setTrace({
        ...run,
        phase: missing ? "missing" : "failed",
        entries: [
          ...run.entries,
          {
            time: now,
            text: missing ? "GEMINI_API_KEY is missing on the backend" : failure(error),
            kind: "error",
          },
        ],
      });
    }
  }
  return { trace: current, canSend, sending, send, recheck: () => refresh((n) => n + 1) };
}

const labels: Record<Phase, string> = {
  checking: "Checking",
  ready: "Configured",
  missing: "Setup required",
  waiting: "Running",
  complete: "Complete",
  failed: "Failed",
};
function duration(milliseconds: number) {
  return (Math.max(0, milliseconds) / 1000).toFixed(1) + "s";
}

export function AnalysisTerminal({ run }: { run: ReturnType<typeof useGeminiRun> }) {
  const { trace, recheck, sending } = run;
  const busy = sending || trace.phase === "checking";
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (sending) panel.current?.scrollIntoView?.({ block: "nearest" });
  }, [sending]);
  const [clock, setClock] = useState(Date.now);
  useEffect(() => {
    if (!busy) return;
    const interval = window.setInterval(() => setClock(Date.now()), 200);
    return () => window.clearInterval(interval);
  }, [busy]);
  return (
    <section
      ref={panel}
      className="analysis-terminal"
      aria-label="Gemini activity terminal"
      data-phase={trace.phase}
    >
      <div className="terminal-header">
        <Terminal size={16} />
        <strong>Gemini activity</strong>
        <span>{labels[trace.phase]}</span>
        <button
          className="icon-button"
          type="button"
          title="Recheck configuration"
          aria-label="Recheck Gemini configuration"
          disabled={busy}
          onClick={recheck}
        >
          <RefreshCw size={14} />
        </button>
      </div>
      <div className="terminal-lines" role="log" aria-label="Analysis request events" aria-live="polite">
        {trace.model && <code className="terminal-model">{trace.model}</code>}
        {trace.entries.map(({ time, text, kind }, i) => (
          <div key={i} data-kind={kind}>
            <time>{duration(time - trace.started)}</time>
            {kind === "success" ? (
              <Check size={13} />
            ) : kind === "error" ? (
              <CircleAlert size={13} />
            ) : (
              <span aria-hidden="true">›</span>
            )}
            <span>{text}</span>
          </div>
        ))}
        {sending && (
          <div data-kind="waiting">
            <time aria-hidden="true">{duration(clock - trace.started)}</time>
            <LoaderCircle className="spin" size={13} />
            <span>Waiting for the analysis response…</span>
          </div>
        )}
      </div>
      {trace.phase === "missing" && (
        <div className="terminal-setup">
          <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">
            Create a Gemini key <ExternalLink size={13} />
          </a>
          <p>
            Set <code>GEMINI_API_KEY</code> in the project’s root <code>.env</code> file. Recreate the backend
            container, then recheck configuration.
          </p>
        </div>
      )}
    </section>
  );
}
