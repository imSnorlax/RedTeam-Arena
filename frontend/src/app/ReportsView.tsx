import { useCallback, useEffect, useState } from "react";
import { Download, FileText, Printer } from "lucide-react";
import { api, download, type Assessment, type ReportEdition, type Role } from "../api/client";
import { assessmentLabel, humanDate, messageOf, score, severities, type RecordsState } from "./records";

const sections = ["Authorization", "Severity summary", "Findings", "Recommendations", "Evidence"];
export function ReportsView({
  workspace,
  assessments,
  role,
  records,
}: {
  workspace: string;
  assessments: Assessment[];
  role: Role;
  records: RecordsState;
}) {
  const [rows, setRows] = useState<ReportEdition[]>([]);
  const [target, setTarget] = useState("");
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [mode, setMode] = useState("Technical");
  const [included, setIncluded] = useState(sections);
  const [notice, setNotice] = useState("");
  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      setRows(await api<ReportEdition[]>(`/workspaces/${workspace}/reports`));
      setError("");
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setLoading(false);
    }
  }, [workspace]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  const origins = new Map(assessments.map((a) => [a.scope.target_id ?? a.scope.origin, a.scope.origin]));
  const choices = assessments.filter((a) => !target || (a.scope.target_id ?? a.scope.origin) === target);
  const run = choices.find((a) => a.id === selected) ?? choices[0];
  const findings = records.items.filter((f) => f.assessment_id === run?.id);
  const complete = run && !records.loading && !records.failed.includes(run.id);
  async function generate() {
    if (!run) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await download(
        `/workspaces/${workspace}/assessments/${run.id}/report.pdf`,
        `arena-assessment-${run.id}.pdf`,
      );
      setNotice("PDF edition generated.");
      await refresh();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }
  function toggle(name: string) {
    setIncluded((current) =>
      current.includes(name) ? current.filter((x) => x !== name) : [...current, name],
    );
  }
  return (
    <>
      <div className="section-title">
        <div>
          <h1>Reports</h1>
          <p>Preview a custom brief or export a complete assessment edition.</p>
        </div>
      </div>
      {error && (
        <div className="form-notice error" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="form-notice success" role="status">
          {notice}
        </div>
      )}
      <div className="reports-layout">
        <section className="panel report-options">
          <h2>Report settings</h2>
          <label>
            Target
            <select
              value={target}
              onChange={(e) => {
                setTarget(e.target.value);
                setSelected("");
              }}
            >
              <option value="">All targets</option>
              {[...origins].map(([id, origin]) => (
                <option key={id} value={id}>
                  {origin}
                </option>
              ))}
            </select>
          </label>
          <label>
            Assessment
            <select
              aria-label="Assessment for report"
              value={run?.id ?? ""}
              onChange={(e) => setSelected(e.target.value)}
            >
              {!run && <option value="">No assessments</option>}
              {choices.map((a) => (
                <option value={a.id} key={a.id}>
                  {assessmentLabel(a)}
                </option>
              ))}
            </select>
          </label>
          <h3>Preview format</h3>
          <div className="segments">
            {["Executive", "Technical"].map((v) => (
              <button
                key={v}
                aria-pressed={mode === v}
                onClick={() => {
                  setMode(v);
                  setIncluded(v === "Executive" ? sections.slice(0, 3) : sections);
                }}
              >
                {v}
              </button>
            ))}
          </div>
          <div>
            {sections.map((section) => (
              <label className="check" key={section}>
                <input
                  type="checkbox"
                  checked={included.includes(section)}
                  onChange={() => toggle(section)}
                />
                {section}
              </label>
            ))}
          </div>
          <button
            className="secondary-button"
            disabled={!complete || role === "viewer"}
            onClick={() => window.print()}
          >
            <Printer size={15} />
            Print custom preview
          </button>
          <button className="primary-button" disabled={!run || busy || role === "viewer"} onClick={generate}>
            <Download size={15} />
            {busy ? "Generating…" : "Export full PDF"}
          </button>
          <small>
            {role === "viewer"
              ? "Viewer access is read-only."
              : "Preview settings apply to printing. PDF export saves all sections in the standard server format."}
          </small>
        </section>
        <article className="paper">
          <div className="paper-head">
            <strong>Arena.ai</strong>
            <span>{mode} preview</span>
          </div>
          <h2>Security assessment</h2>
          {!run ? (
            <p>Open an assessment to create your first report.</p>
          ) : (
            <>
              <p>
                {run.scope.origin} · {humanDate(run.created_at)}
              </p>
              <p>{run.purpose}</p>
              {included.includes("Authorization") && (
                <>
                  <h3>Authorization</h3>
                  <code>
                    {run.scope.method} {run.scope.path}
                  </code>
                  <p>
                    {run.scope.authorization_ref} · {humanDate(run.scope.valid_from)} –{" "}
                    {humanDate(run.scope.valid_until)}
                  </p>
                </>
              )}
              {!complete ? (
                <p>{records.loading ? "Loading findings…" : "Finding records unavailable."}</p>
              ) : (
                <>
                  {included.includes("Severity summary") && (
                    <>
                      <h3>Severity summary</h3>
                      <div className="paper-counts">
                        {severities.map((s) => (
                          <div key={s}>
                            <b>{findings.filter((f) => f.severity === s).length}</b>
                            {s}
                          </div>
                        ))}
                      </div>
                    </>
                  )}
                  {sections.slice(2).some((name) => included.includes(name)) &&
                    (findings.length ? (
                      findings.map((f) => (
                        <section key={f.id}>
                          <h3>{f.title}</h3>
                          {included.includes("Findings") && (
                            <>
                              <p>
                                {f.severity} · {f.remediation_status.replaceAll("_", " ")}
                              </p>
                              {mode === "Technical" && (
                                <>
                                  <code>
                                    CVSS {score(f)} · {f.cwe} · {f.affected_endpoint}
                                  </code>
                                  <p>{f.description}</p>
                                </>
                              )}
                            </>
                          )}
                          {included.includes("Recommendations") && (
                            <p>
                              <b>Recommendation</b> · {f.remediation_recommendation || "None supplied"}
                            </p>
                          )}
                          {included.includes("Evidence") &&
                            f.evidence.map((e) => <pre key={e.id}>{e.excerpt}</pre>)}
                        </section>
                      ))
                    ) : (
                      <p>No findings recorded.</p>
                    ))}
                </>
              )}
            </>
          )}
        </article>
      </div>
      <section className="panel editions">
        <h2>Saved PDF editions</h2>
        {loading ? (
          <p>Loading report editions…</p>
        ) : rows.length ? (
          rows.map((r) => (
            <div className="activity-row" key={r.id}>
              <FileText size={18} />
              <span className="activity-details">
                <strong>
                  {r.target || "Assessment"} · Edition {r.edition}
                </strong>
                <small>
                  {humanDate(r.created_at)} · <code>{r.assessment_id}</code>
                </small>
              </span>
              <button
                className="secondary-button"
                disabled={!r.pdf_available}
                onClick={() =>
                  download(
                    `/workspaces/${workspace}/reports/${r.id}/download`,
                    `arena-assessment-${r.assessment_id}-edition-${r.edition}.pdf`,
                  ).catch((e) => setError(e.message))
                }
              >
                Download
              </button>
            </div>
          ))
        ) : (
          <p>No report editions yet.</p>
        )}
      </section>
    </>
  );
}
