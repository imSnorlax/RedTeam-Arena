import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronRight,
  LoaderCircle,
  Terminal,
  X,
  Zap,
} from "lucide-react";
import { savedToken } from "../api/client";

export type EnumStatus = "idle" | "running" | "done" | "error";

type Line = {
  id: number;
  type: "log" | "gemini" | "error" | "success";
  text: string;
};

type Props = {
  assessmentId: string;
  workspaceId: string;
  onDone: (created: number) => void;
  onClose: () => void;
  onViewFindings?: () => void;
};

let _id = 0;
const uid = () => ++_id;

export function EnumerationTerminal({ assessmentId, workspaceId, onDone, onClose, onViewFindings }: Props) {
  const [lines, setLines] = useState<Line[]>([]);
  const [status, setStatus] = useState<EnumStatus>("idle");
  const [summary, setSummary] = useState<{ created: number; skipped: number } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const esRef = useRef<EventSource | null>(null);

  function push(type: Line["type"], text: string) {
    setLines((prev) => [...prev, { id: uid(), type, text }]);
  }

  function start() {
    if (status === "running") return;
    setLines([]);
    setSummary(null);
    setStatus("running");

    const token = savedToken();
    // EventSource doesn't support custom headers — pass token as query param
    // The backend reads it from ?token= for SSE routes only.
    const url = `/api/v1/workspaces/${workspaceId}/assessments/${assessmentId}/enumerate?token=${encodeURIComponent(token ?? "")}`;
    const es = new EventSource(url);
    esRef.current = es;

    es.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data) as {
          type: string;
          text?: string;
          created?: number;
          skipped?: number;
        };
        if (payload.type === "log") {
          push("log", payload.text ?? "");
        } else if (payload.type === "gemini") {
          push("gemini", payload.text ?? "");
        } else if (payload.type === "error") {
          push("error", payload.text ?? "Unknown error");
          setStatus("error");
          es.close();
        } else if (payload.type === "done") {
          const created = payload.created ?? 0;
          const skipped = payload.skipped ?? 0;
          setSummary({ created, skipped });
          push("success", `Enumeration complete — ${created} new finding${created === 1 ? "" : "s"} saved${skipped ? `, ${skipped} duplicate${skipped === 1 ? "" : "s"} skipped` : ""}.`);
          setStatus("done");
          es.close();
          onDone(created);
        }
      } catch {
        // ignore parse errors
      }
    };

    es.onerror = () => {
      push("error", "Connection to the enumeration stream lost. Check the backend.");
      setStatus("error");
      es.close();
    };
  }

  // Auto-scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [lines]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      esRef.current?.close();
    };
  }, []);

  const isRunning = status === "running";
  const isDone = status === "done";
  const isError = status === "error";

  return (
    <div className="enum-terminal-wrap">
      <div className="enum-terminal">
        {/* Header */}
        <div className="enum-header">
          <Terminal size={15} />
          <strong>Gemini Enumeration</strong>
          <span className={`enum-badge ${status}`}>
            {isRunning && <LoaderCircle size={11} className="spin" />}
            {isDone && <Check size={11} />}
            {isError && <AlertCircle size={11} />}
            {status === "idle" ? "Ready" : status === "running" ? "Running" : isDone ? "Complete" : "Failed"}
          </span>
          <button
            className="icon-button enum-close"
            aria-label="Close terminal"
            onClick={() => {
              esRef.current?.close();
              onClose();
            }}
          >
            <X size={15} />
          </button>
        </div>

        {/* Terminal body */}
        <div className="enum-body" role="log" aria-live="polite" aria-label="Enumeration output">
          {status === "idle" && (
            <div className="enum-idle">
              <Zap size={28} strokeWidth={1.4} />
              <p>Gemini will fetch the target, analyze HTTP headers, HTML, forms, links, scripts, and cookies, then identify all security vulnerabilities it can observe.</p>
              <p className="enum-note">This runs entirely on the backend. No browser extensions or local tools needed.</p>
            </div>
          )}

          {lines.map((line) => (
            <div key={line.id} className={`enum-line ${line.type}`}>
              <span className="enum-prefix">
                {line.type === "gemini" ? (
                  <ChevronRight size={12} />
                ) : line.type === "error" ? (
                  <AlertCircle size={12} />
                ) : line.type === "success" ? (
                  <Check size={12} />
                ) : (
                  <span className="enum-dot" />
                )}
              </span>
              <span>{line.text}</span>
            </div>
          ))}

          {isRunning && (
            <div className="enum-line running">
              <span className="enum-prefix">
                <LoaderCircle size={12} className="spin" />
              </span>
              <span>Waiting for Gemini…</span>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Footer actions */}
        <div className="enum-footer">
          {summary && (
            <span className="enum-summary">
              <Check size={13} />
              {summary.created} finding{summary.created === 1 ? "" : "s"} imported
              {summary.skipped > 0 ? `, ${summary.skipped} duplicate${summary.skipped === 1 ? "" : "s"} skipped` : ""}
            </span>
          )}
          <div className="enum-actions">
            {isDone && onViewFindings && (
              <button className="primary-button" onClick={onViewFindings}>
                View Findings →
              </button>
            )}
            {(status === "idle" || status === "done" || status === "error") && (
              <button className="secondary-button" onClick={start}>
                <Zap size={14} />
                {status === "idle" ? "Run Enumeration" : "Run Again"}
              </button>
            )}
            {isRunning && (
              <button
                className="secondary-button"
                onClick={() => {
                  esRef.current?.close();
                  setStatus("error");
                  push("error", "Enumeration cancelled by user.");
                }}
              >
                Cancel
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
