import { useState } from "react";
import { ArrowRight } from "lucide-react";
import type { Assessment, Finding, Role } from "../api/client";
import { FindingTable, SearchField, matches } from "./FindingTable";
import { assessmentLabel, fixed, open, priority, severities, type RecordsState } from "./records";

type Props = {
  assessments: Assessment[];
  role: Role;
  validationMode: boolean;
  onCompare: () => void;
  records: RecordsState;
  inspect: (f: Finding) => void;
};
export function FindingsView({
  assessments,
  validationMode,
  onCompare,
  records,
  inspect,
}: Props) {
  const [assessmentId, setAssessmentId] = useState("");
  const [target, setTarget] = useState("");
  const [severity, setSeverity] = useState("all");
  const [status, setStatus] = useState("all");
  const [verification, setVerification] = useState("all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("severity");
  const origins = new Map(assessments.map((a) => [a.scope.target_id ?? a.scope.origin, a.scope.origin]));
  const choices = assessments.filter((a) => !target || (a.scope.target_id ?? a.scope.origin) === target);
  const ids = new Set(choices.filter((a) => !assessmentId || assessmentId === a.id).map((a) => a.id));
  const items = records.items.filter((f) => ids.has(f.assessment_id));
  const visible = items
    .filter(
      (f) =>
        (severity === "all" || severity === f.severity) &&
        (status === "all" || status === f.remediation_status) &&
        (verification === "all" || verification === f.verification_status) &&
        matches(f, query),
    )
    .sort((a, b) =>
      sort === "severity"
        ? priority(a, b)
        : (sort === "recent" ? -1 : 1) * (Date.parse(a.created_at) - Date.parse(b.created_at)),
    );
  return (
    <>
      <div className="section-title">
        <div>
          <h1>{validationMode ? "Remediation" : "Findings"}</h1>
          <p>
            {validationMode
              ? "Track resolution and verify fixes against the recorded evidence."
              : "Review scanner findings and evidence across your assessments."}
          </p>
        </div>
        {validationMode ? (
          <button className="secondary-button" onClick={onCompare}>
            Compare assessments
            <ArrowRight size={15} />
          </button>
        ) : null}
      </div>
      <div className="toolbar">
        <select
          aria-label="Filter target"
          value={target}
          onChange={(e) => {
            setTarget(e.target.value);
            setAssessmentId("");
          }}
        >
          <option value="">All targets</option>
          {[...origins].map(([id, origin]) => (
            <option key={id} value={id}>
              {origin}
            </option>
          ))}
        </select>
        <select
          aria-label="Assessment"
          value={assessmentId}
          onChange={(e) => setAssessmentId(e.target.value)}
        >
          <option value="">All assessments</option>
          {choices.map((a) => (
            <option key={a.id} value={a.id}>
              {assessmentLabel(a)}
            </option>
          ))}
        </select>
      </div>
      {validationMode && !records.loading && !records.failed.length && <Progress items={items} />}
      <section className="panel ledger">
        <div className="panel-header">
          <h2>
            {validationMode ? "Verification ledger" : "Triage"} · {records.loading ? "…" : visible.length}
          </h2>
          <SearchField
            label="Search findings"
            value={query}
            change={setQuery}
            placeholder="Search title, endpoint, OWASP or CWE"
          />
        </div>
        <div className="toolbar">
          <div className="segments" role="group" aria-label="Filter severity">
            {["all", ...severities].map((s) => (
              <button key={s} aria-pressed={severity === s} onClick={() => setSeverity(s)}>
                {s}
              </button>
            ))}
          </div>
          <select
            aria-label="Filter remediation status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="all">All remediation states</option>
            {["open", "in_remediation", "fixed"].map((x) => (
              <option value={x} key={x}>
                {x.replaceAll("_", " ")}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter verification status"
            value={verification}
            onChange={(e) => setVerification(e.target.value)}
          >
            <option value="all">All verification states</option>
            {[
              "new",
              "under_review",
              "confirmed",
              "false_positive",
              "in_remediation",
              "fixed",
              "reopened",
            ].map((x) => (
              <option value={x} key={x}>
                {x.replaceAll("_", " ")}
              </option>
            ))}
          </select>
          <select aria-label="Sort findings" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="severity">Sort by severity</option>
            <option value="recent">Newest first</option>
            <option value="oldest">Oldest first</option>
          </select>
        </div>
        {records.loading ? (
          <p>Loading findings…</p>
        ) : visible.length ? (
          <FindingTable items={visible} assessments={assessments} inspect={inspect} ledger={validationMode} />
        ) : (
          <div className="compact-empty">
            <p>
              {records.failed.length
                ? "No matching records in available assessments."
                : items.length
                  ? "No findings match these filters."
                  : "No stored findings. Import a passive ZAP report into an open assessment."}
            </p>
          </div>
        )}
      </section>
    </>
  );
}
function Progress({ items }: { items: Finding[] }) {
  const series = severities.map((key) => {
    const group = items.filter((f) => f.severity === key);
    return { key, total: group.length, current: group.filter(open).length, done: group.filter(fixed).length };
  });
  const peak = Math.max(1, ...series.map((row) => row.total));
  return (
    <div className="progress-grid">
      <section className="panel">
        <h2>Baseline vs. current exposure</h2>
        <div className="legend">
          <span>All recorded findings</span>
          <span>Still open</span>
        </div>
        <div className="columns">
          {series.map(({ key, total, current }) => (
            <div key={key}>
              <div>
                {[total, current].map((n, i) => (
                  <span key={i} style={{ height: (100 * n) / peak + "%" }}>
                    <b>{n}</b>
                  </span>
                ))}
              </div>
              <small>{key}</small>
            </div>
          ))}
        </div>
      </section>
      <section className="panel">
        <h2>Fixes by severity</h2>
        {series.map(({ key, done, total }) => (
          <div className="progress-line" key={key}>
            <span>{key}</span>
            <progress max={total || 1} value={done} aria-label={key + " fixed"} />
            <code>
              {done} / {total}
            </code>
          </div>
        ))}
      </section>
    </div>
  );
}
