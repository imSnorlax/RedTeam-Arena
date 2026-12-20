import { useCallback, useEffect, useState } from "react";
import { api, type Assessment, type Finding } from "../api/client";

export const severities = ["critical", "high", "medium", "low", "info"];
export const humanDate = (date: string) =>
  new Date(date).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
export const fixed = (f: Finding) => f.remediation_status === "fixed";
export const verified = (f: Finding) => fixed(f) && ["confirmed", "fixed"].includes(f.verification_status);
export const open = (f: Finding) => !fixed(f) && f.verification_status !== "false_positive";
export const priority = (a: Finding, b: Finding) =>
  severities.indexOf(a.severity) - severities.indexOf(b.severity) ||
  (b.cvss_score ?? -1) - (a.cvss_score ?? -1) ||
  Date.parse(b.created_at) - Date.parse(a.created_at);
export const score = (f: Finding) => f.cvss_score?.toFixed(1) ?? "—";
export const findingPath = (workspace: string, f: Finding) =>
  `/workspaces/${workspace}/assessments/${f.assessment_id}/findings/${f.id}`;
export const assessmentLabel = (a: Assessment) =>
  `${a.scope.origin}${a.scope.path} · ${humanDate(a.created_at)} · ${a.purpose} · ${a.id.slice(0, 8)}`;
export const messageOf = (e: unknown) =>
  e instanceof Error ? e.message : "Unable to load workspace records.";

export type RecordsState = { items: Finding[]; loading: boolean; failed: string[]; refresh: () => void };
export const emptyRecords: RecordsState = { items: [], loading: false, failed: [], refresh: () => {} };

// The existing API lists findings per assessment. Bound parallel reads and
// discard superseded results whenever the inventory or workspace changes.
export function useFindings(workspace: string, assessments: Assessment[], enabled: boolean) {
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision((v) => v + 1), []);
  const [state, setState] = useState<Omit<RecordsState, "refresh">>({ items: [], loading: true, failed: [] });
  useEffect(() => {
    let active = true;
    if (!enabled || !workspace) {
      setState({ items: [], loading: true, failed: [] });
      return;
    }
    setState((old) => ({ ...old, loading: true }));
    const rows: Finding[] = [],
      failed: string[] = [];
    let cursor = 0;
    async function worker() {
      while (active && cursor < assessments.length) {
        const { id } = assessments[cursor++];
        try {
          const page = await api<Finding[]>(`/workspaces/${workspace}/assessments/${id}/findings`);
          rows.push(...page);
        } catch {
          failed.push(id);
        }
      }
    }
    void Promise.all(Array.from({ length: Math.min(4, assessments.length) }, worker)).then(() => {
      if (active) setState({ items: rows.sort(priority), failed, loading: false });
    });
    return () => {
      active = false;
    };
  }, [workspace, assessments, revision, enabled]);
  return { ...state, refresh };
}
