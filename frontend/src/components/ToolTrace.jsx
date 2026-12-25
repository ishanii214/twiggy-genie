import { useState } from "react";

export default function ToolTrace({ calls }) {
  const [open, setOpen] = useState(false);
  if (!calls || calls.length === 0) return null;

  return (
    <div className="trace-box">
      <button
        type="button"
        className="trace-toggle"
        onClick={() => setOpen((v) => !v)}
      >
        {open ? "Hide" : "Show"} tool trace ({calls.length})
      </button>
      {open && (
        <div className="trace-list">
          {calls.map((call, idx) => (
            <div key={idx} className={call.is_error ? "trace-item error" : "trace-item"}>
              <div className="trace-head">
                <code>{call.name}</code>
                <span className={call.is_error ? "badge err" : "badge ok"}>
                  {call.is_error ? "blocked / error" : "ok"}
                </span>
              </div>
              {call.arguments && Object.keys(call.arguments).length > 0 && (
                <pre>{JSON.stringify(call.arguments, null, 2)}</pre>
              )}
              {call.result && (
                <pre>{JSON.stringify(call.result, null, 2)}</pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
