import { useState } from "react";

const DIET_LABELS = { jain: "Jain", veg: "Veg", eggetarian: "Eggetarian", nonveg: "Non-veg" };

export default function McpModal({ user, onClose }) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");

  const mcpUrl = `${window.location.origin}/mcp`;

  const generateToken = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/eval/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          city: user.city,
          diet: user.diet,
          allergens: user.allergens || [],
          budget: user.default_budget || 500,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not mint test token");
      setToken(data.token);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const configSnippet = JSON.stringify(
    {
      mcpServers: {
        "twiggy-genie": {
          url: mcpUrl,
          headers: {
            Authorization: `Bearer ${token || "<YOUR_BEARER_TOKEN>"}`,
          },
        },
      },
    },
    null,
    2
  );

  const copy = async (label, value) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(label);
      setTimeout(() => setCopied(""), 1800);
    } catch {
      // Ignore clipboard permission issues.
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-card wide"
        role="dialog"
        aria-modal="true"
        aria-label="Connect your own AI"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head-row">
          <div>
            <span className="modal-kicker">Remote Streamable HTTP · 8 tools</span>
            <h2>Connect your own AI</h2>
            <p className="subtitle">
              Use Twiggy Genie directly inside Claude Desktop, Cursor, or MCP Inspector
              with the exact same server-side guardrails.
            </p>
          </div>
          <button type="button" className="icon-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <div className="info-row">
          <span className="info-label">Endpoint</span>
          <code className="info-code">{mcpUrl}</code>
          <button
            type="button"
            className="ghost-btn sm"
            onClick={() => copy("url", mcpUrl)}
          >
            {copied === "url" ? "Copied" : "Copy"}
          </button>
        </div>

        <div className="tool-chip-row">
          {[
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
          ].map((tool) => (
            <code key={tool} className="tool-pill-mini">
              {tool}
            </code>
          ))}
        </div>

        <div className="token-box">
          <div className="token-head">
            <span>24h Bearer token ({user.city} · {DIET_LABELS[user.diet] || user.diet})</span>
            <button
              type="button"
              className="primary-btn sm"
              onClick={generateToken}
              disabled={busy}
            >
              {busy ? "Minting…" : token ? "Mint new token" : "Generate token"}
            </button>
          </div>
          {token && (
            <div className="info-row compact">
              <code className="info-code truncate">{token}</code>
              <button
                type="button"
                className="ghost-btn sm"
                onClick={() => copy("token", token)}
              >
                {copied === "token" ? "Copied" : "Copy"}
              </button>
            </div>
          )}
          {error && <p className="error-text">{error}</p>}
        </div>

        <div className="config-box">
          <div className="token-head">
            <span>Claude / Cursor MCP config</span>
            <button
              type="button"
              className="ghost-btn sm"
              onClick={() => copy("cfg", configSnippet)}
            >
              {copied === "cfg" ? "Copied" : "Copy JSON"}
            </button>
          </div>
          <pre className="code-block">{configSnippet}</pre>
        </div>
      </div>
    </div>
  );
}
