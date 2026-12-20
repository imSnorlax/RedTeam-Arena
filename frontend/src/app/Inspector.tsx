import { AnalysisTerminal, useGeminiRun } from "./AnalysisTerminal";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Check, ClipboardCheck, LoaderCircle, Send, Sparkles } from "lucide-react";
import { api, type Assessment, type Finding, type Role, type Validation } from "../api/client";
import { AnalysisCard, type Analysis } from "./AssistantView";
import { Dialog } from "./Dialog";
import { Severity } from "./FindingTable";
import { findingPath, fixed, humanDate, messageOf, score, verified } from "./records";

const tabs = ["Gemini AI", "HTTP Evidence", "Validation"] as const;
type Props = {
  workspace: string;
  item: Finding;
  assessment?: Assessment;
  role: Role;
  validation: boolean;
  close: () => void;
  refresh: () => void;
};
export function Inspector({ workspace, item, assessment, role, validation, close, refresh }: Props) {
  const [tab, setTab] = useState<(typeof tabs)[number]>(validation ? "Validation" : "Gemini AI");
  const [finding, setFinding] = useState(item);
  const path = findingPath(workspace, finding);
  const [saving, setSaving] = useState(false);
  const [revision, update] = useState(0);
  const [history, setHistory] = useState<Validation[] | null>(null);
  const [historyError, setHistoryError] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const form = useRef<HTMLFormElement>(null);
  const canEdit = role !== "viewer";
  useEffect(() => {
    let active = true;
    setHistoryError("");
    api<Validation[]>(path + "/validations")
      .then((rows) => {
        if (active) setHistory(rows);
      })
      .catch((e) => {
        if (active) setHistoryError(messageOf(e));
      });
    return () => {
      active = false;
    };
  }, [path, revision]);
  async function review(remediation_status: "open" | "in_remediation") {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const next = await api<Finding>(path, {
        method: "PATCH",
        body: {
          verification_status: remediation_status === "in_remediation" ? "in_remediation" : "under_review",
          remediation_status,
        },
      });
      setFinding(next);
      setNotice("Remediation status updated.");
      refresh();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setSaving(false);
    }
  }
  async function validate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const el = e.currentTarget;
    const d = new FormData(el);
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api(path + "/validations", {
        method: "POST",
        body: {
          expected: d.get("expected"),
          observed: d.get("observed"),
          evidence: d.get("evidence"),
          verdict: d.get("verdict"),
        },
      });
      el.reset();
      setNotice("Validation saved with its supporting evidence.");
      update((n) => n + 1);
      refresh();
      const rows = await api<Finding[]>(
        `/workspaces/${workspace}/assessments/${item.assessment_id}/findings`,
      );
      const updated = rows.find((f) => f.id === item.id);
      if (updated) setFinding(updated);
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setSaving(false);
    }
  }
  const states = [
    ["Open", "Return to triage", finding.remediation_status === "open", () => review("open")],
    [
      "In Review",
      "In remediation",
      finding.remediation_status === "in_remediation",
      () => review("in_remediation"),
    ],
    [
      "Fixed",
      "Record a passing check",
      fixed(finding),
      () => {
        const verdict = form.current?.querySelector("select");
        if (verdict) verdict.value = "pass";
        form.current?.querySelector("textarea")?.focus();
      },
    ],
    [
      "Verified",
      "Review validation history",
      verified(finding),
      () => document.getElementById("history")?.focus(),
    ],
  ] as const;
  return (
    <Dialog title="Finding Inspector" close={close} drawer>
      <div className="metadata">
        <Severity value={finding.severity} />
        <code>CVSS {score(finding)}</code>
        <Severity value={finding.remediation_status} />
      </div>
      <h2 className="inspect-title">{finding.title}</h2>
      <code className="endpoint">
        <b>{assessment?.scope.method}</b> {finding.affected_endpoint}
      </code>
      <div className="inspector-tabs" role="tablist" aria-label="Inspector tabs">
        {tabs.map((t, i) => (
          <button
            key={t}
            role="tab"
            id={"inspector-tab-" + i}
            aria-controls={"inspector-panel-" + i}
            aria-selected={tab === t}
            tabIndex={tab === t ? 0 : -1}
            onKeyDown={(event) => {
              if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) return;
              event.preventDefault();
              const next =
                event.key === "Home"
                  ? 0
                  : event.key === "End"
                    ? tabs.length - 1
                    : (i + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
              setTab(tabs[next]);
              document.getElementById("inspector-tab-" + next)?.focus();
            }}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id="inspector-panel-0"
        aria-labelledby="inspector-tab-0"
        hidden={tab !== "Gemini AI"}
      >
        <Gemini path={path} canEdit={canEdit} finding={finding} />
      </div>
      <div
        role="tabpanel"
        id="inspector-panel-1"
        aria-labelledby="inspector-tab-1"
        hidden={tab !== "HTTP Evidence"}
        className="evidence"
      >
        <div className="metadata">
          <code>{finding.owasp_category ?? "OWASP unmapped"}</code>
          <code>{finding.cwe ?? "CWE unmapped"}</code>
          <code>
            Parameter ·{" "}
            {finding.evidence.map((ev) => ev.excerpt.match(/^Parameter:\s*(.+)$/im)?.[1]).find(Boolean) ??
              "Not recorded"}
          </code>
        </div>
        <h3>Request scope</h3>
        <pre>
          {assessment
            ? `${assessment.scope.method} ${assessment.scope.origin}${assessment.scope.path}`
            : finding.affected_endpoint}
        </pre>
        <h3>Scanner description</h3>
        <p>{finding.description || "No description supplied."}</p>
        <h3>Response evidence</h3>
        <p>Stored scanner excerpts only. Full HTTP captures are unavailable.</p>
        {finding.evidence.length ? (
          finding.evidence.map((ev) => (
            <section key={ev.id}>
              <small>
                {ev.source} · {humanDate(ev.created_at)}
              </small>
              <pre>{ev.excerpt}</pre>
            </section>
          ))
        ) : (
          <p>No evidence stored for this finding.</p>
        )}
        <h3>Scanner recommendation</h3>
        <p>{finding.remediation_recommendation || "No recommendation supplied."}</p>
      </div>
      <div
        role="tabpanel"
        id="inspector-panel-2"
        aria-labelledby="inspector-tab-2"
        hidden={tab !== "Validation"}
      >
        <div className="transitions">
          {states.map(([label, hint, active, action]) => (
            <button
              key={label}
              className="card-soft"
              data-selected={active}
              disabled={saving || (!canEdit && label !== "Verified")}
              onClick={action}
            >
              <strong>
                {label}
                {active && <Check size={15} />}
              </strong>
              <small>{hint}</small>
            </button>
          ))}
        </div>
        <p>
          Only a passing validation with evidence can verify a fix. Current verification is{" "}
          {finding.verification_status.replaceAll("_", " ")}.
        </p>
        {error && (
          <p className="form-notice error" role="alert">
            {error}
          </p>
        )}
        {notice && (
          <p className="form-notice success" role="status">
            {notice}
          </p>
        )}
        {canEdit && (
          <form ref={form} className="workflow-form" onSubmit={validate}>
            <h3>Record validation</h3>
            <label>
              Expected result
              <textarea required name="expected" maxLength={2000} />
            </label>
            <label>
              Observed result
              <textarea required name="observed" maxLength={2000} />
            </label>
            <label>
              Validation evidence
              <textarea required name="evidence" maxLength={3000} />
            </label>
            <label>
              Outcome
              <select name="verdict">
                <option value="pass">Pass</option>
                <option value="fail">Fail</option>
                <option value="inconclusive">Inconclusive</option>
              </select>
            </label>
            <button className="primary-button" disabled={saving}>
              <ClipboardCheck size={16} />
              Save validation
            </button>
          </form>
        )}
        <h3 id="history" tabIndex={-1}>
          Validation history
        </h3>
        {historyError ? (
          <p role="alert">{historyError}</p>
        ) : !history ? (
          <p>Loading validation history…</p>
        ) : history.length ? (
          history.map((v) => (
            <blockquote key={v.id}>
              <b>{v.verdict.toUpperCase()}</b> · {humanDate(v.created_at)}
              <p>Expected · {v.expected}</p>
              <p>Observed · {v.observed}</p>
              <small>Evidence · {v.evidence}</small>
            </blockquote>
          ))
        ) : (
          <p>No validation records.</p>
        )}
      </div>
    </Dialog>
  );
}

function Gemini({ path, finding, canEdit }: { path: string; finding: Finding; canEdit: boolean }) {
  const [history, setHistory] = useState<Analysis[]>([]);
  const run = useGeminiRun(path);
  const [loading, setLoading] = useState(true);
  const { sending } = run;
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    let active = true;
    api<{ items: Analysis[] }>(path + "/assistant")
      .then((r) => {
        if (active) setHistory(r.items);
      })
      .catch((e) => {
        if (active) setError(messageOf(e));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [path]);
  async function analyze(e: FormEvent) {
    e.preventDefault();
    if (!canEdit || loading) return;
    const result = await run.send(finding, message);
    if (result) {
      setHistory((rows) => [result, ...rows]);
      setMessage("");
    }
  }
  const result = history[0]?.result;
  const suggested =
    result?.secure_code_example || [result?.suggested_remediation].flat().filter(Boolean).join("\n");
  const patch = suggested || finding.remediation_recommendation;
  return (
    <>
      <div className="cause">
        <h3>
          <Sparkles size={16} />
          Root cause
        </h3>
        <p>
          {loading
            ? "Loading analysis…"
            : String(
                result?.root_cause ||
                  result?.summary ||
                  "Ask Gemini to explain this finding using the recorded evidence.",
              )}
        </p>
        <small>AI analysis requires human review.</small>
      </div>
      <div className="diff">
        <pre>
          <b>− Vulnerable · scanner description</b>
          {"\n"}
          {finding.description || "No description supplied."}
        </pre>
        <pre>
          <b>+ Recommended Patch · {suggested ? "Gemini" : "scanner"}</b>
          {"\n"}
          {String(patch || "No patch supplied.")}
        </pre>
      </div>
      {error && (
        <p className="form-notice error" role="alert">
          {error}
        </p>
      )}
      <AnalysisTerminal run={run} />
      <form className="workflow-form" onSubmit={analyze}>
        <label>
          Ask Gemini
          <textarea
            placeholder="Ask about the cause, evidence or fix…"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            disabled={!canEdit || sending}
            maxLength={2000}
          />
        </label>
        {canEdit ? (
          <div className="row-actions">
            <button
              type="button"
              className="quiet-action"
              disabled={sending}
              onClick={() =>
                setMessage("Explain the root cause and recommend a secure fix based on the stored evidence.")
              }
            >
              Suggest a question
            </button>
            <button className="primary-button" disabled={!message.trim() || loading || !run.canSend}>
              {sending ? <LoaderCircle className="spin" size={15} /> : <Send size={15} />}Ask Gemini
            </button>
          </div>
        ) : (
          <p>Viewer access is read-only.</p>
        )}
      </form>
      {history.map((item) => (
        <AnalysisCard key={item.id} item={item} />
      ))}
    </>
  );
}
