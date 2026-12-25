import { useEffect, useRef, useState } from "react";
import { api, streamChatMessage } from "./api.js";

const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
const DIETS = ["jain", "veg", "eggetarian", "nonveg"];
const ALLERGENS = [
  "dairy",
  "egg",
  "fish",
  "gluten",
  "peanut",
  "shellfish",
  "soy",
  "tree_nut",
];

function AuthView({ onSignedIn }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState([]);
  const [budget, setBudget] = useState(500);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const toggleAllergen = (item) =>
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item]
    );

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const user =
        mode === "login"
          ? await api.login({ email, password })
          : await api.signup({
              email,
              password,
              name: name || null,
              city,
              address: address || null,
              diet,
              allergens,
              default_budget: Number(budget) || 500,
            });
      onSignedIn(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-shell">
      <form className="auth-card" onSubmit={submit}>
        <h1>Twiggy Genie</h1>
        <p className="subtitle">Safe, guardrail-enforced food ordering over MCP</p>

        <div className="tab-row">
          <button
            type="button"
            className={mode === "login" ? "tab active" : "tab"}
            onClick={() => setMode("login")}
          >
            Sign in
          </button>
          <button
            type="button"
            className={mode === "signup" ? "tab active" : "tab"}
            onClick={() => setMode("signup")}
          >
            Create account
          </button>
        </div>

        <label>
          Email
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
          />
        </label>
        <label>
          Password
          <input
            type="password"
            required
            minLength={mode === "signup" ? 8 : 1}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="At least 8 characters"
          />
        </label>

        {mode === "signup" && (
          <>
            <label>
              Name
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Optional"
              />
            </label>
            <div className="grid-2">
              <label>
                City
                <select value={city} onChange={(e) => setCity(e.target.value)}>
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Diet
                <select value={diet} onChange={(e) => setDiet(e.target.value)}>
                  {DIETS.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label>
              Address label
              <input
                type="text"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="Display label (ETA uses city centroid)"
              />
            </label>
            <label>
              Default budget (₹)
              <input
                type="number"
                min={50}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
              />
            </label>
            <div className="field">
              <span>Allergens to avoid</span>
              <div className="chip-grid">
                {ALLERGENS.map((item) => (
                  <button
                    key={item}
                    type="button"
                    className={allergens.includes(item) ? "chip selected" : "chip"}
                    onClick={() => toggleAllergen(item)}
                  >
                    {item}
                  </button>
                ))}
              </div>
            </div>
          </>
        )}

        {error && <p className="error-text">{error}</p>}
        <button className="primary-btn" type="submit" disabled={busy}>
          {busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
    </div>
  );
}

function ProfileModal({ user, onClose, onSaved }) {
  const [city, setCity] = useState(user.city);
  const [address, setAddress] = useState(user.address || "");
  const [diet, setDiet] = useState(user.diet);
  const [allergens, setAllergens] = useState(user.allergens || []);
  const [budget, setBudget] = useState(user.default_budget);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const toggleAllergen = (item) =>
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item]
    );

  const save = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const updated = await api.updateMe({
        city,
        address: address || null,
        diet,
        allergens,
        default_budget: Number(budget) || 500,
      });
      onSaved(updated);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <form className="modal-card" onSubmit={save} onClick={(e) => e.stopPropagation()}>
        <h2>Your profile</h2>
        <div className="grid-2">
          <label>
            City
            <select value={city} onChange={(e) => setCity(e.target.value)}>
              {CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label>
            Diet
            <select value={diet} onChange={(e) => setDiet(e.target.value)}>
              {DIETS.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label>
          Address label
          <input
            type="text"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
          />
        </label>
        <label>
          Default budget (₹)
          <input
            type="number"
            min={50}
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
          />
        </label>
        <div className="field">
          <span>Allergens to avoid</span>
          <div className="chip-grid">
            {ALLERGENS.map((item) => (
              <button
                key={item}
                type="button"
                className={allergens.includes(item) ? "chip selected" : "chip"}
                onClick={() => toggleAllergen(item)}
              >
                {item}
              </button>
            ))}
          </div>
        </div>
        {error && <p className="error-text">{error}</p>}
        <div className="modal-actions">
          <button type="button" className="ghost-btn" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary-btn" disabled={busy}>
            {busy ? "Saving..." : "Save profile"}
          </button>
        </div>
      </form>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const [chatError, setChatError] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    api
      .me()
      .then((me) => setUser(me))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    (async () => {
      const sessions = await api.listSessions();
      const active = sessions[0] || (await api.createSession());
      if (cancelled) return;
      setSessionId(active.id);
      const history = await api.listMessages(active.id);
      if (cancelled) return;
      const formatted = [];
      for (const row of history) {
        if (row.role === "user" || row.role === "assistant") {
          formatted.push({
            id: row.id,
            role: row.role,
            text: row.content?.text || "",
          });
        }
      }
      setMessages(formatted);
    })();
    return () => {
      cancelled = true;
    };
  }, [user]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const sendMessage = async (textToSend) => {
    const text = textToSend.trim();
    if (!text || !sessionId || streaming) return;
    setInput("");
    setChatError("");
    setStreaming(true);

    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: "user", text },
    ]);

    try {
      await streamChatMessage(sessionId, text, (event) => {
        if (event.type === "message") {
          setMessages((prev) => [
            ...prev,
            { id: `a-${Date.now()}`, role: "assistant", text: event.text },
          ]);
        } else if (event.type === "error") {
          setChatError(event.message || "Something went wrong.");
        }
      });
    } catch (err) {
      setChatError(err.message);
    } finally {
      setStreaming(false);
    }
  };

  const handleLogout = async () => {
    await api.logout();
    setUser(null);
    setSessionId(null);
    setMessages([]);
  };

  if (loading) {
    return <div className="center-note">Loading Twiggy Genie...</div>;
  }

  if (!user) {
    return <AuthView onSignedIn={setUser} />;
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <strong>Twiggy Genie</strong>
          <span className="pill">{user.city}</span>
          <span className="pill">{user.diet}</span>
          {user.allergens.length > 0 && (
            <span className="pill warn">Avoid: {user.allergens.join(", ")}</span>
          )}
        </div>
        <div className="topbar-actions">
          <button className="ghost-btn" onClick={() => setShowProfile(true)}>
            Profile
          </button>
          <button className="ghost-btn" onClick={handleLogout}>
            Sign out
          </button>
        </div>
      </header>

      <main className="main-grid single">
        <section className="chat-panel">
          <div className="message-list">
            {messages.length === 0 && (
              <div className="empty-state">
                Ask Genie to find safe restaurants, check menus, or place an order.
              </div>
            )}
            {messages.map((m) => (
              <div key={m.id} className={`bubble ${m.role}`}>
                {m.text}
              </div>
            ))}
            {streaming && <div className="bubble assistant muted">Thinking...</div>}
            <div ref={endRef} />
          </div>

          {chatError && <div className="error-banner">{chatError}</div>}

          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask for dosa under 300, view your cart, or confirm an order..."
              disabled={streaming}
            />
            <button className="primary-btn" type="submit" disabled={streaming || !input.trim()}>
              Send
            </button>
          </form>
        </section>
      </main>

      {showProfile && (
        <ProfileModal
          user={user}
          onClose={() => setShowProfile(false)}
          onSaved={setUser}
        />
      )}
    </div>
  );
}
