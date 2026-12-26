import { useState } from "react";

const TOOL_LABELS = {
  search_restaurants: "Search",
  get_menu: "Menu",
  add_to_cart: "Cart update",
  view_cart: "View cart",
  preview_order: "Preview",
  place_order: "Place order",
  track_order: "Track",
  cancel_order: "Cancel",
};

function summarizeCall(call) {
  const res = call.result;
  if (call.is_error) {
    if (res && typeof res === "object") {
      return `${res.code || "ERROR"}${res.message ? ` — ${res.message}` : ""}`;
    }
    return "Blocked / failed";
  }
  if (!res || typeof res !== "object") return "Completed";

  switch (call.name) {
    case "search_restaurants": {
      const count = res.total_matches ?? (res.restaurants || []).length;
      if (count === 0 && res.no_match_reason) return res.no_match_reason;
      return `Found ${count} safe restaurant${count === 1 ? "" : "s"}`;
    }
    case "get_menu": {
      const dishes = (res.dishes || []).length;
      const hidden = (res.hidden_by_diet || 0) + (res.hidden_by_allergen || 0);
      return `${dishes} safe dish${dishes === 1 ? "" : "es"}${hidden ? ` (${hidden} filtered)` : ""}`;
    }
    case "add_to_cart": {
      const total = res.cart?.total ?? 0;
      const count = (res.cart?.items || []).reduce((acc, i) => acc + (i.quantity || 0), 0);
      return count > 0 ? `${count} item${count === 1 ? "" : "s"} · ₹${total}` : "Cart emptied";
    }
    case "view_cart": {
      const total = res.total ?? res.cart?.total ?? 0;
      const items = res.items || res.cart?.items || [];
      return items.length ? `${items.length} line(s) · ₹${total}` : "Empty cart";
    }
    case "preview_order":
      return `₹${res.cart?.total ?? 0}${res.requires_reconfirmation ? " · Needs 2nd yes" : " · Ready"}`;
    case "place_order":
      return res.status === "placed"
        ? `Placed ${res.order_id}`
        : `Reconfirm ₹${res.total}`;
    case "track_order":
      return `${res.order_id || "Order"} · ${res.status || ""}`;
    case "cancel_order":
      return `Cancelled ${res.order_id || ""}`;
    default:
      return "Completed";
  }
}

export default function ToolTrace({ calls }) {
  const [open, setOpen] = useState(false);
  const [rawIdx, setRawIdx] = useState(null);
  if (!calls || calls.length === 0) return null;

  const hasError = calls.some((c) => c.is_error);

  return (
    <div className="trace-box">
      <button
        type="button"
        className={`trace-toggle ${hasError ? "has-error" : ""}`}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="trace-toggle-dot" />
        <span>
          {calls.length} MCP step{calls.length === 1 ? "" : "s"}
          {hasError ? " · guardrail triggered" : " · verified"}
        </span>
        <span className="trace-chevron">{open ? "▴" : "▾"}</span>
      </button>

      {open && (
        <div className="trace-list">
          {calls.map((call, idx) => (
            <div
              key={idx}
              className={call.is_error ? "trace-item error" : "trace-item"}
            >
              <div className="trace-head">
                <div className="trace-title">
                  <span className="trace-kind">
                    {TOOL_LABELS[call.name] || call.name}
                  </span>
                  <code className="trace-name">{call.name}</code>
                </div>
                <div className="trace-right">
                  <span className={call.is_error ? "badge err" : "badge ok"}>
                    {call.is_error ? "blocked" : "ok"}
                  </span>
                  <button
                    type="button"
                    className="json-toggle"
                    onClick={() => setRawIdx((cur) => (cur === idx ? null : idx))}
                  >
                    {rawIdx === idx ? "hide" : "json"}
                  </button>
                </div>
              </div>
              <div className="trace-summary">{summarizeCall(call)}</div>
              {rawIdx === idx && (
                <div className="trace-raw">
                  {call.arguments && Object.keys(call.arguments).length > 0 && (
                    <pre>{JSON.stringify(call.arguments, null, 2)}</pre>
                  )}
                  {call.result && (
                    <pre>{JSON.stringify(call.result, null, 2)}</pre>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
