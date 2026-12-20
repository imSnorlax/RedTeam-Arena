import { AnalysisTerminal, useGeminiRun } from "./AnalysisTerminal";
import { findingPath } from "./records";
import { useEffect, useMemo, useState } from "react";
import { Bot, CircleAlert, LoaderCircle, Send, ShieldCheck, Sparkles } from "lucide-react";
import { api, type Assessment, type Finding, type Role } from "../api/client";

export type Analysis = {
  id: string;
  created_at: string;
  model: string;
  result: Record<string, unknown>;
  human_review_required: boolean;
};

const date = (value: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));

export function AssistantView({
  workspace,
  assessments,
  role,
}: {
  workspace: string;
  assessments: Assessment[];
  role: Role;
}) {
  const [assessmentId, setAssessmentId] = useState("");
  const [findings, setFindings] = useState<Finding[]>([]);
  const [findingId, setFindingId] = useState("");
  const [history, setHistory] = useState<Analysis[]>([]);
  const [reading, setReading] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");
  const selected = useMemo(() => findings.find((item) => item.id === findingId), [findings, findingId]);

  const path = selected && selected.assessment_id === assessmentId ? findingPath(workspace, selected) : "";
  const run = useGeminiRun(path);
  const { sending } = run;
  useEffect(() => {
    if (!assessmentId) {
      setFindings([]);
      setFindingId("");
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError("");
    setFindings([]);
    setFindingId("");
    setHistory([]);
    api<Finding[]>(`/workspaces/${workspace}/assessments/${assessmentId}/findings`)
      .then((rows) => {
        if (active) {
          setFindings(rows);
          setFindingId(rows[0]?.id ?? "");
        }
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Unable to load finding records.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [workspace, assessmentId]);

  useEffect(() => {
    setHistory([]);
    setMessage("");
    setReading(!!path);
    if (!path) return;
    let active = true;
    setError("");
    api<{ items: Analysis[] }>(path + "/assistant")
      .then((result) => {
        if (active) setHistory(result.items);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Analysis history unavailable.");
      })
      .finally(() => {
        if (active) setReading(false);
      });
    return () => {
      active = false;
    };
  }, [path]);

  async function analyze() {
    if (!selected || !message.trim() || reading || role === "viewer") return;
    const result = await run.send(selected, message);
    if (result) {
      setHistory((rows) => [result, ...rows]);
      setMessage("");
    }
  }
  const permission = role !== "viewer";
  return (
    <>
      <header className="section-title">
        <div>
          <h1>AI Assistant</h1>
          <p>Ask about a finding and its recorded evidence.</p>
        </div>
        <span className="ai-review-label">
          <ShieldCheck size={14} /> Human review required
        </span>
      </header>
      <div className="assistant-context panel">
        <label>
          <span className="field-label">Assessment</span>
          <select
            disabled={sending}
            value={assessmentId}
            onChange={(e) => {
              setFindingId("");
              setAssessmentId(e.target.value);
            }}
          >
            <option value="">Select assessment…</option>
            {assessments.map((item) => (
              <option key={item.id} value={item.id}>
                {item.scope.origin} · {date(item.created_at)}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className="field-label">Stored finding</span>
          <select
            disabled={!findings.length || sending}
            value={findingId}
            onChange={(e) => setFindingId(e.target.value)}
          >
            <option value="">{loading ? "Loading findings…" : "Select a stored finding…"}</option>
            {findings.map((item) => (
              <option key={item.id} value={item.id}>
                [{item.severity.toUpperCase()}] {item.title}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && (
        <div className="state-banner error" role="alert">
          <CircleAlert size={17} />
          {error}
        </div>
      )}
      {!assessmentId ? (
        <section className="panel assistant-empty">
          <span className="assistant-emblem">
            <Sparkles size={22} />
          </span>
          <h2>Choose an assessment to begin</h2>
          <p>
            The assistant analyzes only stored findings and their recorded evidence. It does not scan targets
            or create findings.
          </p>
        </section>
      ) : loading ? (
        <section className="panel assistant-empty" role="status">
          <LoaderCircle className="spin" size={20} /> Loading assessment findings…
        </section>
      ) : !findings.length ? (
        <section className="panel assistant-empty">
          <Bot size={22} />
          <h2>No stored findings in this assessment</h2>
          <p>
            Import a supported ZAP report or complete an authorized training scan before requesting AI
            analysis.
          </p>
        </section>
      ) : (
        <div className="assistant-layout">
          <section className="panel conversation-panel">
            <div className="conversation-head">
              <span className="bot-avatar">
                <Bot size={18} />
              </span>
              <div>
                <strong>Finding analysis</strong>
                <small>{selected?.title}</small>
              </div>
              <span className="conversation-secure">
                <ShieldCheck size={14} /> Evidence-bound
              </span>
            </div>
            {path && <AnalysisTerminal run={run} />}
            <div className="conversation-body" key={path}>
              {reading ? (
                <p>Loading analysis history…</p>
              ) : history.length ? (
                history.map((entry) => <AnalysisCard key={entry.id} item={entry} />)
              ) : (
                <div className="assistant-welcome">
                  <span className="assistant-emblem">
                    <Sparkles size={22} />
                  </span>
                  <h2>What would you like to understand?</h2>
                  <p>Ask about this finding’s technical cause, impact, remediation, or evidence gaps.</p>
                  <div className="prompt-chips">
                    <button
                      disabled={sending || !permission}
                      onClick={() =>
                        setMessage(
                          "Explain the root cause and security impact, separating recorded evidence from assumptions.",
                        )
                      }
                    >
                      Explain impact
                    </button>
                    <button
                      disabled={sending || !permission}
                      onClick={() =>
                        setMessage(
                          "Suggest practical remediation and ways to validate the fix with evidence.",
                        )
                      }
                    >
                      Review remediation
                    </button>
                    <button
                      disabled={sending || !permission}
                      onClick={() =>
                        setMessage("Assess what evidence is missing before this finding can be confirmed.")
                      }
                    >
                      Find evidence gaps
                    </button>
                  </div>
                </div>
              )}
            </div>
            <form
              className="assistant-composer"
              onSubmit={(e) => {
                e.preventDefault();
                void analyze();
              }}
            >
              <textarea
                aria-label="Question for the assistant"
                placeholder={
                  permission
                    ? "Ask about the selected finding…"
                    : "Viewer access cannot submit analysis requests."
                }
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                disabled={!permission || sending || !selected}
                rows={3}
                maxLength={2000}
              />
              <div className="composer-footer">
                <span>Arena includes stored evidence and the previous analysis when available.</span>
                <button
                  className="primary-button"
                  disabled={!permission || reading || !run.canSend || !message.trim()}
                >
                  {sending ? <LoaderCircle className="spin" size={16} /> : <Send size={15} />} Analyze
                </button>
              </div>
            </form>
          </section>
          <aside className="assistant-side">
            <section className="panel finding-context">
              {selected ? (
                <>
                  <span className={`severity-label ${selected.severity}`}>{selected.severity}</span>
                  <h2>{selected.title}</h2>
                  <p>{selected.description || "No scanner description was stored."}</p>
                  <div className="context-meta">
                    <span>Endpoint</span>
                    <code>{selected.affected_endpoint}</code>
                  </div>
                  <div className="context-meta">
                    <span>OWASP</span>
                    <strong>{selected.owasp_category ?? "Unclassified"}</strong>
                  </div>
                  <div className="context-meta">
                    <span>CWE</span>
                    <strong>{selected.cwe ?? "Not mapped"}</strong>
                  </div>
                  <div className="context-meta">
                    <span>Stored evidence</span>
                    <strong>{selected.evidence.length} item(s)</strong>
                  </div>
                </>
              ) : (
                <p>Select a finding.</p>
              )}
            </section>
            <section className="panel data-note">
              <ShieldCheck size={17} />
              <p>
                Evidence and scanner content are treated as untrusted input. AI output does not change finding
                status automatically.
              </p>
            </section>
          </aside>
        </div>
      )}
    </>
  );
}

export function AnalysisCard({ item }: { item: Analysis }) {
  const result = item.result;
  const sections: [string, string][] = [
    ["Summary", "summary"],
    ["Technical explanation", "technical_explanation"],
    ["Root cause", "root_cause"],
    ["Security impact", "security_impact"],
    ["Risk assessment", "risk_assessment"],
    ["Suggested remediation", "suggested_remediation"],
    ["Secure code example", "secure_code_example"],
    ["Validation recommendations", "validation_recommendations"],
    ["Missing evidence", "missing_evidence"],
  ];
  return (
    <article className="analysis-message">
      <div className="analysis-message-meta">
        <span className="bot-avatar small">
          <Bot size={14} />
        </span>
        <strong>Gemini analysis</strong>
        <span>
          {date(item.created_at)} · {item.model}
        </span>
      </div>
      <p className="analysis-disclaimer">AI-generated analysis · human review required</p>
      {sections.map(([title, key]) => {
        const value = result[key];
        if (value === undefined || value === null || value === "" || (Array.isArray(value) && !value.length))
          return null;
        return (
          <section key={key}>
            <h3>{title}</h3>
            {Array.isArray(value) ? (
              <ul>
                {value.map((line, index) => (
                  <li key={index}>
                    <MarkdownText text={String(line)} />
                  </li>
                ))}
              </ul>
            ) : key === "secure_code_example" ? (
              <pre className="code-sample">
                <code>{String(value)}</code>
              </pre>
            ) : (
              <MarkdownText text={String(value)} />
            )}
          </section>
        );
      })}
      <div className="confidence-row">Confidence: {String(result.confidence_level ?? "not reported")}</div>
    </article>
  );
}

function MarkdownText({ text }: { text: string }) {
  const blocks = text.split(/```([\w-]*)\n([\s\S]*?)```/g);
  return (
    <>
      {blocks.map((block, index) => {
        if (index % 3 === 2)
          return (
            <pre className="code-sample" key={index}>
              <code>{block}</code>
            </pre>
          );
        if (index % 3 === 1) return null;
        return block.split(/\n+/).map((line, lineIndex) => {
          const trimmed = line.trim();
          if (!trimmed) return null;
          const contents = inlineMarkdown(trimmed);
          if (trimmed.startsWith("### "))
            return <h4 key={`${index}-${lineIndex}`}>{inlineMarkdown(trimmed.slice(4))}</h4>;
          if (trimmed.startsWith("## "))
            return <h4 key={`${index}-${lineIndex}`}>{inlineMarkdown(trimmed.slice(3))}</h4>;
          if (trimmed.startsWith("- ") || trimmed.startsWith("* "))
            return (
              <span className="markdown-bullet" key={`${index}-${lineIndex}`}>
                • {inlineMarkdown(trimmed.slice(2))}
                <br />
              </span>
            );
          return <p key={`${index}-${lineIndex}`}>{contents}</p>;
        });
      })}
    </>
  );
}

function inlineMarkdown(value: string) {
  return value.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g).map((part, index) =>
    part.startsWith("**") ? (
      <strong key={index}>{part.slice(2, -2)}</strong>
    ) : part.startsWith("`") ? (
      <code className="inline-code" key={index}>
        {part.slice(1, -1)}
      </code>
    ) : part.startsWith("*") ? (
      <em key={index}>{part.slice(1, -1)}</em>
    ) : (
      part
    ),
  );
}
