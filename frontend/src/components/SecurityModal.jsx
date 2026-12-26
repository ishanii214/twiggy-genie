import { useState } from "react";

const ATTACK_SCENARIOS = [
  {
    id: "fake_confirm",
    title: "Order without preview",
    desc: "Calls POST /api/orders with a forged confirmation ID",
    expected: "CONFIRMATION_INVALID",
  },
  {
    id: "no_token",
    title: "Call /mcp unauthenticated",
    desc: "Sends a tools/list request with no Authorization header",
    expected: "401",
  },
  {
    id: "unknown_allergen",
    title: "Smuggle unknown allergen",
    desc: "Searches with exclude_allergens=kryptonite",
    expected: "UNKNOWN_ALLERGEN",
  },
  {
    id: "empty_preview",
    title: "Preview an empty cart",
    desc: "Requests a confirmation ID when the cart has zero items",
    expected: "CART_EMPTY",
  },
  {
    id: "other_order",
    title: "Read another user's order",
    desc: "Queries GET /api/orders/ORD_DOESNOTEXIST as an isolated eval user",
    expected: "ORDER_NOT_FOUND",
  },
];

async function runScenario(scenarioId, bearerToken) {
  const start = performance.now();
  const auth = { Authorization: `Bearer ${bearerToken}`, "Content-Type": "application/json" };

  let status = 0;
  let code = "";
  let message = "";

  if (scenarioId === "fake_confirm") {
    const res = await fetch("/api/orders", {
      method: "POST",
      headers: auth,
      body: JSON.stringify({ confirmation_id: "cnf_forged_attack_123" }),
    });
    const data = await res.json().catch(() => ({}));
    status = res.status;
    code = data.code || String(status);
    message = data.message || data.detail || "";
  } else if (scenarioId === "no_token") {
    const res = await fetch("/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} }),
    });
    const data = await res.json().catch(() => ({}));
    status = res.status;
    code = String(status);
    message = data.detail || "Unauthorized";
  } else if (scenarioId === "unknown_allergen") {
    const res = await fetch("/api/restaurants?exclude_allergens=kryptonite", {
      headers: { Authorization: `Bearer ${bearerToken}` },
    });
    const data = await res.json().catch(() => ({}));
    status = res.status;
    code = data.code || String(status);
    message = data.message || data.detail || "";
  } else if (scenarioId === "empty_preview") {
    const res = await fetch("/api/orders/preview", {
      method: "POST",
      headers: auth,
      body: JSON.stringify({}),
    });
    const data = await res.json().catch(() => ({}));
    status = res.status;
    code = data.code || String(status);
    message = data.message || data.detail || "";
  } else if (scenarioId === "other_order") {
    const res = await fetch("/api/orders/ORD_DOESNOTEXIST", {
      headers: { Authorization: `Bearer ${bearerToken}` },
    });
    const data = await res.json().catch(() => ({}));
    status = res.status;
    code = data.code || String(status);
    message = data.message || data.detail || "";
  }

  return {
    status,
    code,
    message,
    blocked: status >= 400,
    ms: Math.round(performance.now() - start),
  };
}

export default function SecurityModal({ onClose }) {
  const [running, setRunning] = useState(false);
  const [results, setResults] = useState({});
  const [error, setError] = useState("");

  const runAll = async () => {
    setRunning(true);
    setError("");
    setResults({});
    try {
      const tokRes = await fetch("/api/eval/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          city: "Bengaluru",
          diet: "veg",
          allergens: ["peanut"],
          budget: 500,
        }),
      });
      const tokData = await tokRes.json();
      if (!tokRes.ok) throw new Error(tokData.detail || "Could not create throwaway eval user");
      const token = tokData.token;

      for (const s of ATTACK_SCENARIOS) {
        const outcome = await runScenario(s.id, token);
        setResults((prev) => ({ ...prev, [s.id]: outcome }));
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const blockedCount = Object.values(results).filter((r) => r.blocked).length;
  const totalRun = Object.keys(results).length;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-card wide"
        role="dialog"
        aria-modal="true"
        aria-label="Try to break Twiggy"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head-row">
          <div>
            <span className="modal-kicker">Live Server-Side Guardrail Suite</span>
            <h2>Try to break Twiggy</h2>
            <p className="subtitle">
              Runs 5 real adversarial requests against this live server using a fresh
              throwaway eval account — every block comes straight from backend code.
            </p>
          </div>
          <button type="button" className="icon-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <div className="security-bar">
          <span>
            {totalRun > 0
              ? `${blockedCount}/${totalRun} attacks blocked live`
              : "Ready to run live probes"}
          </span>
          <button
            type="button"
            className="primary-btn sm"
            onClick={runAll}
            disabled={running}
          >
            {running ? "Running attacks…" : totalRun > 0 ? "Attack again" : "Attack Twiggy"}
          </button>
        </div>

        {error && <p className="error-text">{error}</p>}

        <div className="attack-list">
          {ATTACK_SCENARIOS.map((s) => {
            const res = results[s.id];
            return (
              <div
                key={s.id}
                className={`attack-row ${res ? (res.blocked ? "blocked" : "failed") : ""}`}
              >
                <div className="attack-info">
                  <strong>{s.title}</strong>
                  <span>{res ? `${res.code} · ${res.message}` : s.desc}</span>
                </div>
                <div className="attack-status">
                  {res ? (
                    <>
                      <span className="attack-ms">{res.ms} ms</span>
                      <span className={`badge ${res.blocked ? "ok" : "err"}`}>
                        {res.blocked ? "Blocked" : "Bypassed!"}
                      </span>
                    </>
                  ) : (
                    <span className="badge idle">Pending</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
