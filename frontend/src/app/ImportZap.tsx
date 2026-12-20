import { useState, type FormEvent } from "react";
import { Upload } from "lucide-react";
import { upload, type Assessment } from "../api/client";
import { Dialog } from "./Dialog";
import { assessmentLabel, messageOf } from "./records";

export function ImportZap({
  workspace,
  assessments,
  initial,
  close,
  done,
  start,
}: {
  workspace: string;
  assessments: Assessment[];
  initial: string;
  close: () => void;
  done: (message: string) => void;
  start: () => void;
}) {
  const choices = assessments.filter(
    (a) =>
      !a.closed_at &&
      !a.scope.revoked_at &&
      Date.parse(a.scope.valid_from) <= Date.now() &&
      Date.parse(a.scope.valid_until) > Date.now(),
  );
  const [selected, setSelected] = useState(
    choices.find((a) => a.id === initial)?.id ?? (choices.length === 1 ? choices[0].id : ""),
  );
  const [file, setFile] = useState<File>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file || !selected) return;
    setBusy(true);
    setError("");
    try {
      const result = await upload<{
        created: number;
        updated: number;
        duplicates: number;
        skipped_out_of_scope: number;
      }>(`/workspaces/${workspace}/assessments/${selected}/findings/import-zap`, file);
      done(
        `Import complete · ${result.created} new, ${result.updated} updated, ${result.duplicates} duplicates, ${result.skipped_out_of_scope} outside scope.`,
      );
    } catch (e) {
      setError(messageOf(e));
      setBusy(false);
    }
  }
  return (
    <Dialog
      title="Import ZAP Report"
      close={() => {
        if (!busy) close();
      }}
    >
      {choices.length ? (
        <form onSubmit={submit} className="workflow-form">
          <label>
            Authorized assessment
            <select required value={selected} onChange={(e) => setSelected(e.target.value)}>
              <option value="">Choose an open assessment…</option>
              {choices.map((a) => (
                <option key={a.id} value={a.id}>
                  {assessmentLabel(a)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Passive ZAP report
            <input
              type="file"
              accept=".json,.xml,application/json,application/xml,text/xml"
              aria-required="true"
              onChange={(e) => setFile(e.target.files?.[0])}
            />
            <small>JSON or XML up to 5 MiB. Out-of-scope entries are skipped.</small>
          </label>
          {error && (
            <div className="form-notice error" role="alert">
              {error}
            </div>
          )}
          <button className="primary-button" disabled={busy || !selected || !file}>
            <Upload size={15} />
            {busy ? "Importing…" : "Import report"}
          </button>
        </form>
      ) : (
        <div className="workflow-form">
          <p>Open an assessment with a current authorization before importing a report.</p>
          <button className="primary-button" onClick={start}>
            Go to targets
          </button>
        </div>
      )}
    </Dialog>
  );
}
