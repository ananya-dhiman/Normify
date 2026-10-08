// Output of the server-side obligation classifier. Shown, never used to hide
// anything: its labels are weak-labeled and not yet hand-checked.
export default function ObligationBadge({ value }) {
  if (value === 'obligation') {
    return (
      <span className="badge badge-sm badge-obligation" title="The circular's text creates a compliance duty (model prediction)">
        Action required
      </span>
    );
  }
  if (value === 'informational') {
    return (
      <span className="badge badge-sm badge-informational" title="Definitional, procedural or advisory text (model prediction)">
        For information
      </span>
    );
  }
  return null;
}
