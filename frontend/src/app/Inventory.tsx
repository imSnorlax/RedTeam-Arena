import { useState } from "react";
import { Check, Clock3, Globe2, LockKeyhole, Plus, ShieldX, Zap } from "lucide-react";
import type { Assessment, Role, Target } from "../api/client";
import { humanDate, open, severities, type RecordsState } from "./records";
import { SearchField, Severity } from "./FindingTable";
import { EnumerationTerminal } from "./EnumerationTerminal";

type Search = { search: string; setSearch: (s: string) => void; role: Role; records: RecordsState };

type TargetProps = Search & {
  targets: Target[];
  count: number;
  create: () => void;
  details: (t: Target) => void;
  openAssessment: (t: Target) => void;
  archive: (t: Target) => void;
  assessments: Assessment[];
};

export function TargetsView({
  targets,
  count,
  search,
  setSearch,
  create,
  details,
  openAssessment,
  archive,
  role,
  assessments,
  records,
}: TargetProps) {
  return (
    <>
      <div className="section-title">
        <div>
          <h1>Targets</h1>
          <p>
            {count} registered application{count === 1 ? "" : "s"} in this workspace.
          </p>
        </div>
        {role === "owner" && (
          <button className="primary-button" onClick={create}>
            <Plus size={16} />
            Register Target
          </button>
        )}
      </div>
      <div className="toolbar">
        <SearchField
          label="Search targets"
          placeholder="Search targets or origins"
          value={search}
          change={setSearch}
        />
        <span className="toolbar-note">
          <LockKeyhole size={14} />
          Testing requires active, recorded scope
        </span>
      </div>
      {targets.length ? (
        <>
          <section className="target-cards">
            {targets.map((t) => {
              const runs = assessments.filter((a) => a.scope.target_id === t.id);
              const ids = new Set(runs.map((a) => a.id));
              const rows = records.items.filter((f) => ids.has(f.assessment_id));
              const worst = rows.find(open);
              const grade =
                records.loading || !rows.length || records.failed.some((id) => ids.has(id))
                  ? "—"
                  : worst
                    ? (({ critical: "F", high: "D", medium: "C", low: "B", info: "A" } as Record<string, string>)[worst.severity] ?? "—")
                    : "A";
              const refs = [...new Set(t.authorized_scope.map((s) => s.authorization_ref))];
              const last = rows.map((f) => f.created_at).sort().at(-1);
              return (
                <article key={t.id} className="panel target-card">
                  <div className="panel-header">
                    <Globe2 size={20} />
                    <h2>{t.name}</h2>
                    <span className="grade" title="Derived from highest open severity" aria-label={"Exposure grade " + grade}>
                      {grade}
                    </span>
                  </div>
                  <code>{t.base_url}</code>
                  <div className="metadata">
                    <Severity value={t.status} />
                    <span>{t.environment}</span>
                    <span>{t.authorized_scope.length} endpoints</span>
                    {refs.map((ref) => <code key={ref}>{ref}</code>)}
                  </div>
                  <p>Last assessment <strong>{runs.length ? humanDate(runs[0].created_at) : "None"}</strong></p>
                  <p>Latest finding <strong>{last ? humanDate(last) : "—"}</strong></p>
                  <div className="row-actions">
                    <button className="small-action" onClick={() => details(t)}>Details</button>
                    {role !== "viewer" && (
                      <button className="small-action" onClick={() => openAssessment(t)}>
                        <Plus size={13} /> Assessment
                      </button>
                    )}
                    {role === "owner" && (
                      <button className="icon-button danger-button" title="Archive" aria-label={`Archive ${t.name}`} onClick={() => archive(t)}>
                        <ShieldX size={16} />
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </section>
          <p className="grade-key">
            Exposure grade uses the highest open severity across recorded findings. A covers informational or
            resolved findings, B low, C medium, D high and F critical. Ungraded targets lack sufficient finding data.
          </p>
        </>
      ) : (
        <div className="panel empty-state">
          <h2>{search ? "No matching targets" : "No targets have been added"}</h2>
          <p>
            {search
              ? "Try another name or origin."
              : "An owner can register an application and record exact authorized endpoints."}
          </p>
        </div>
      )}
    </>
  );
}

type AssessmentProps = Search & {
  assessments: Assessment[];
  workspace: string;
  close: (a: Assessment) => void;
  onEnumDone: () => void;
  onViewFindings: () => void;
};

export function AssessmentsView({
  assessments,
  workspace,
  search,
  setSearch,
  close,
  role,
  records,
  onEnumDone,
  onViewFindings,
}: AssessmentProps) {
  const [filter, setFilter] = useState("all");
  const [enumTarget, setEnumTarget] = useState<Assessment | null>(null);

  const filtered = assessments.filter(
    (a) =>
      (filter === "all" || (filter === "open" ? !a.closed_at : !!a.closed_at)) &&
      [a.purpose, a.scope.origin, a.scope.path, a.id].join(" ").toLowerCase().includes(search.toLowerCase()),
  );

  const counts = new Map<string, number[]>();
  for (const a of assessments) counts.set(a.id, [0, 0, 0, 0, 0]);
  for (const f of records.items) {
    const group = counts.get(f.assessment_id);
    if (group) group[severities.indexOf(f.severity)]++;
  }
  function total(a: Assessment) {
    return counts.get(a.id)!.reduce((a, b) => a + b, 0);
  }

  return (
    <>
      <div className="section-title">
        <div>
          <h1>Assessments</h1>
          <p>Select an open assessment and run Gemini enumeration to discover vulnerabilities.</p>
        </div>
      </div>

      {enumTarget && (
        <EnumerationTerminal
          assessmentId={enumTarget.id}
          workspaceId={workspace}
          onDone={(created) => { if (created > 0) onEnumDone(); }}
          onClose={() => setEnumTarget(null)}
          onViewFindings={onViewFindings}
        />
      )}

      <div className="toolbar assessment-toolbar">
        <div className="segments" role="group" aria-label="Assessment status">
          {["all", "open", "closed"].map((x) => (
            <button key={x} aria-pressed={filter === x} onClick={() => setFilter(x)}>{x}</button>
          ))}
        </div>
        <SearchField
          label="Search assessments"
          placeholder="Search purpose, endpoint or run ID"
          value={search}
          change={setSearch}
        />
      </div>

      {filtered.length ? (
        <section className="panel history-table">
          <div className="run-row labels">
            <span>Run / endpoint</span>
            <span>Scope</span>
            <span>C / H / M / L</span>
            <span>Delta</span>
            <span>Status</span>
            <span />
          </div>
          {filtered.map((a) => {
            const previous = assessments.find(
              (b) =>
                b.scope.target_id === a.scope.target_id &&
                b.scope.path === a.scope.path &&
                b.scope.method === a.scope.method &&
                Date.parse(b.created_at) < Date.parse(a.created_at),
            );
            const ready = !records.loading && !records.failed.includes(a.id);
            const delta =
              ready && previous && !records.failed.includes(previous.id) ? total(a) - total(previous) : null;
            const left = Date.parse(a.scope.valid_until) - Date.now();
            return (
              <div className="run-row" key={a.id}>
                <div>
                  <strong>{a.scope.origin}</strong>
                  <code className="endpoint"><b>{a.scope.method}</b> {a.scope.path}</code>
                  <small>{a.purpose}</small>
                  <small><code title={a.id}>{a.id.slice(0, 8)}</code> · {humanDate(a.created_at)}</small>
                </div>
                <div>
                  <small>{a.scope.authorization_ref}</small>
                  <small>{humanDate(a.scope.valid_from)} – {humanDate(a.scope.valid_until)}</small>
                  <small>
                    <Clock3 size={12} />{" "}
                    {left <= 0 ? "Expired" : left < 86400000 ? Math.ceil(left / 3600000) + "h left" : Math.ceil(left / 86400000) + "d left"}
                  </small>
                </div>
                <div className="run-counts">
                  {counts.get(a.id)!.slice(0, 4).map((n, i) => (
                    <code key={i} title={severities[i]}>{ready ? n : "—"}</code>
                  ))}
                </div>
                <code title="All findings vs. previous assessment of this endpoint">
                  {delta === null ? "—" : delta > 0 ? "+" + delta : delta}
                </code>
                <Severity value={a.closed_at ? "closed" : left <= 0 ? "expired" : "open"} />
                <div className="run-row-actions">
                  {role !== "viewer" && !a.closed_at && left > 0 && (
                    <>
                      <button
                        className="small-action enum-btn"
                        title="Run Gemini enumeration"
                        onClick={() => setEnumTarget(enumTarget?.id === a.id ? null : a)}
                      >
                        <Zap size={13} />
                        {enumTarget?.id === a.id ? "Hide" : "Enumerate"}
                      </button>
                      <button className="small-action" onClick={() => close(a)}>
                        <Check size={14} /> Close
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </section>
      ) : (
        <div className="panel empty-state">
          <h2>{assessments.length ? "No assessments in this view" : "No assessments recorded"}</h2>
          <p>
            {assessments.length
              ? "Choose another status or change your search."
              : "Open an assessment from a target with a current authorization grant."}
          </p>
        </div>
      )}
    </>
  );
}
