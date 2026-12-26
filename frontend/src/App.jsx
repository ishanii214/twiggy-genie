import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, streamChatMessage, streamOrderTracking } from "./api.js";
import CartSidebar from "./components/CartSidebar.jsx";
import DishResults from "./components/DishResults.jsx";
import PreviewCard from "./components/PreviewCard.jsx";
import ToolTrace from "./components/ToolTrace.jsx";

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

const ACTIVE_STEP_LABELS = {
  search_restaurants: "Searching safe restaurants…",
  get_menu: "Checking menu & allergens…",
  add_to_cart: "Updating your cart…",
  view_cart: "Reading your cart…",
  preview_order: "Building your bill preview…",
  place_order: "Submitting confirmed order…",
  track_order: "Checking live order status…",
  cancel_order: "Cancelling your order…",
};

function BrandLogo({ size = 28 }) {
  return (
    <span className="brand-mark" style={{ width: size, height: size }}>
      <svg viewBox="0 0 24 24" width={size * 0.6} height={size * 0.6} fill="none">
        <path
          d="M12 3.2c-2.9 3.1-5.8 6-5.8 9.8a5.8 5.8 0 0 0 11.6 0c0-3.8-2.9-6.7-5.8-9.8Z"
          fill="currentColor"
        />
        <path
          d="M12 10.6c-1.2 1.2-2.2 2.3-2.2 3.7a2.2 2.2 0 1 0 4.4 0c0-1.4-1-2.5-2.2-3.7Z"
          fill="#ffedd5"
        />
      </svg>
    </span>
  );
}

function getTimeGreeting() {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 11) {
    return { title: "Good morning", subtitle: "Ready for a quick, safe breakfast?" };
  }
  if (hour >= 11 && hour < 16) {
    return { title: "Good afternoon", subtitle: "Let's find something delicious for lunch." };
  }
  if (hour >= 16 && hour < 19) {
    return { title: "Snack time", subtitle: "Craving evening bites or chai snacks?" };
  }
  if (hour >= 19 && hour < 23) {
    return { title: "Good evening", subtitle: "What should Genie order for dinner?" };
  }
  return { title: "Late-night cravings?", subtitle: "Let's see what's still open and safe." };
}

function getStarterPrompts(user) {
  const budget = Math.min(350, user.default_budget || 350);
  const dietLabel = user.diet === "jain" ? "jain" : user.diet === "veg" ? "veg" : "";
  return [
    `Spicy ${dietLabel || "food"} under ₹${budget} in 30 min`.replace(/\s+/g, " "),
    `${budget} ke andar kuch tasty dikhao`,
    user.diet === "jain" ? "Get me a light Jain lunch" : "Find top-rated South Indian near me",
    "Show my cart",
  ];
}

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
    <div className="auth-layout">
      <section className="auth-hero">
        <div className="auth-brand">
          <BrandLogo size={38} />
          <div>
            <strong>Twiggy Genie</strong>
            <span>Food ordering over MCP</span>
          </div>
        </div>

        <div className="hero-copy">
          <h1>Order food safely from any AI assistant.</h1>
          <p>
            Search menus across 6 cities, edit your cart in plain English or Hinglish,
            and check out with hard guardrails enforced in code — never just the prompt.
          </p>
        </div>

        <div className="hero-preview">
          <div className="mini-msg user">
            “300 ke andar spicy veg dinner, no peanuts”
          </div>
          <div className="mini-msg genie">
            Found 4 peanut-free veg spots arriving under 30 min. Preview ready — reply{" "}
            <strong>yes</strong> to place your order.
          </div>
        </div>

        <div className="hero-badges">
          <div className="hero-badge">
            <strong>Zero-trust safety</strong>
            <span>Diet & allergen checks in Python</span>
          </div>
          <div className="hero-badge">
            <strong>2-step checkout</strong>
            <span>Re-confirms orders above ₹2,000</span>
          </div>
          <div className="hero-badge">
            <strong>Remote MCP</strong>
            <span>Works in Claude, Cursor & Inspector</span>
          </div>
        </div>
      </section>

      <section className="auth-form-pane">
        <form className="auth-card" onSubmit={submit}>
          <div>
            <h2>{mode === "login" ? "Welcome back" : "Create your profile"}</h2>
            <p className="subtitle">
              {mode === "login"
                ? "Sign in to chat with Genie and track live orders."
                : "Your diet, allergens, and budget are enforced on every tool call."}
            </p>
          </div>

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
              <div className="grid-2">
                <label>
                  Name
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Optional"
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
              </div>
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
          <button className="primary-btn lg" type="submit" disabled={busy}>
            {busy
              ? "Please wait…"
              : mode === "login"
                ? "Sign in to Twiggy Genie"
                : "Create account & start"}
          </button>
        </form>
      </section>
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
      <form
        className="modal-card"
        onSubmit={save}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head">
          <h2>Safety & delivery profile</h2>
          <p className="subtitle">
            Every search, cart update, and order enforces these limits.
          </p>
        </div>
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
            {busy ? "Saving…" : "Save profile"}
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
  const [activeStep, setActiveStep] = useState("");
  const [showProfile, setShowProfile] = useState(false);
  const [mobileDrawer, setMobileDrawer] = useState(false);
  const [chatError, setChatError] = useState("");
  const [cart, setCart] = useState(null);
  const [latestOrder, setLatestOrder] = useState(null);
  const [usualOrders, setUsualOrders] = useState([]);
  const [activePreview, setActivePreview] = useState(null);
  const [activeReconfirmation, setActiveReconfirmation] = useState(null);
  const [liveTrace, setLiveTrace] = useState([]);
  const [sidebarBusy, setSidebarBusy] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [listening, setListening] = useState(false);
  const lastStatusRef = useRef(null);
  const recognitionRef = useRef(null);
  const endRef = useRef(null);

  const supportsVoiceIn = useMemo(
    () =>
      typeof window !== "undefined" &&
      Boolean(window.SpeechRecognition || window.webkitSpeechRecognition),
    []
  );
  const greeting = useMemo(() => getTimeGreeting(), []);

  const refreshSidebar = useCallback(async () => {
    try {
      setCart(await api.getCart());
    } catch {
      // Ignore transient cart fetch errors.
    }
    try {
      const order = await api.latestOrder();
      setLatestOrder(order);
      lastStatusRef.current = `${order.order_id}:${order.status}`;
    } catch {
      setLatestOrder(null);
    }
    try {
      setUsualOrders(await api.usualOrders());
    } catch {
      setUsualOrders([]);
    }
  }, []);

  useEffect(() => {
    api
      .me()
      .then((me) => setUser(me))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  const loadSession = useCallback(
    async (sid) => {
      setSessionId(sid);
      setActivePreview(null);
      setActiveReconfirmation(null);
      setLiveTrace([]);
      setChatError("");
      const history = await api.listMessages(sid);
      const formatted = [];
      let pendingCalls = [];
      for (const row of history) {
        if (row.role === "tool") {
          pendingCalls = row.content?.calls || [];
        } else if (row.role === "user") {
          formatted.push({ id: row.id, role: "user", text: row.content?.text || "" });
          pendingCalls = [];
        } else if (row.role === "assistant") {
          formatted.push({
            id: row.id,
            role: "assistant",
            text: row.content?.text || "",
            calls: pendingCalls,
          });
          pendingCalls = [];
        }
      }
      setMessages(formatted);
      await refreshSidebar();
    },
    [refreshSidebar]
  );

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    (async () => {
      const sessions = await api.listSessions();
      const active = sessions[0] || (await api.createSession());
      if (!cancelled) await loadSession(active.id);
    })();
    return () => {
      cancelled = true;
    };
  }, [user, loadSession]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming, liveTrace, activePreview, activeReconfirmation]);

  // Live order tracking pushed over SSE into both sidebar and chat feed (G3).
  const activeOrderId = latestOrder?.order_id;
  const activeOrderStatus = latestOrder?.status;
  useEffect(() => {
    if (
      !activeOrderId ||
      activeOrderStatus === "DELIVERED" ||
      activeOrderStatus === "CANCELLED"
    ) {
      return;
    }
    return streamOrderTracking(activeOrderId, (updated) => {
      setLatestOrder(updated);
      const key = `${updated.order_id}:${updated.status}`;
      if (lastStatusRef.current && lastStatusRef.current !== key) {
        setMessages((prev) => [
          ...prev,
          {
            id: `st-${Date.now()}`,
            role: "status",
            text: `Order ${updated.order_id} is now ${updated.status.replaceAll("_", " ")}`,
          },
        ]);
      }
      lastStatusRef.current = key;
    });
  }, [activeOrderId, activeOrderStatus]);

  const speak = useCallback(
    (text) => {
      if (!voiceEnabled || typeof window === "undefined" || !window.speechSynthesis) return;
      try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = "en-IN";
        window.speechSynthesis.speak(utter);
      } catch {
        // Ignore speech synthesis errors.
      }
    },
    [voiceEnabled]
  );

  const sendMessage = async (textToSend) => {
    const text = textToSend.trim();
    if (!text || !sessionId || streaming) return;
    setInput("");
    setChatError("");
    setStreaming(true);
    setActiveStep("Thinking…");
    setLiveTrace([]);

    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: "user", text },
    ]);

    const turnCalls = [];
    try {
      await streamChatMessage(sessionId, text, (event) => {
        if (event.type === "tool_call") {
          setActiveStep(ACTIVE_STEP_LABELS[event.name] || `Calling ${event.name}…`);
        } else if (event.type === "tool_result") {
          turnCalls.push(event);
          setLiveTrace([...turnCalls]);
        } else if (event.type === "preview") {
          setActivePreview(event.preview);
          setActiveReconfirmation(null);
        } else if (event.type === "reconfirmation") {
          setActiveReconfirmation(event.placement);
        } else if (event.type === "order_placed") {
          setActivePreview(null);
          setActiveReconfirmation(null);
        } else if (event.type === "message") {
          setMessages((prev) => [
            ...prev,
            {
              id: `a-${Date.now()}`,
              role: "assistant",
              text: event.text,
              calls: [...turnCalls],
            },
          ]);
          setLiveTrace([]);
          setActiveStep("");
          speak(event.text);
        } else if (event.type === "error") {
          setChatError(event.message || "Something went wrong.");
        }
      });
    } catch (err) {
      setChatError(err.message);
    } finally {
      setStreaming(false);
      setActiveStep("");
      await refreshSidebar();
    }
  };

  const toggleVoiceInput = () => {
    if (!supportsVoiceIn) return;
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    const rec = new SR();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      if (transcript) {
        setInput(transcript);
        sendMessage(transcript);
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const handleNewChat = async () => {
    const fresh = await api.createSession();
    await loadSession(fresh.id);
  };

  const handleClearCart = async () => {
    setSidebarBusy(true);
    try {
      await api.clearCart();
      setActivePreview(null);
      setActiveReconfirmation(null);
      await refreshSidebar();
    } finally {
      setSidebarBusy(false);
    }
  };

  const handleCancelOrder = async (orderId) => {
    setSidebarBusy(true);
    try {
      const updated = await api.cancelOrder(orderId);
      setLatestOrder(updated);
      lastStatusRef.current = `${updated.order_id}:${updated.status}`;
      setMessages((prev) => [
        ...prev,
        { id: `st-${Date.now()}`, role: "status", text: `Order ${orderId} was cancelled` },
      ]);
    } catch (err) {
      setChatError(err.message);
    } finally {
      setSidebarBusy(false);
    }
  };

  const handleLogout = async () => {
    await api.logout();
    setUser(null);
    setSessionId(null);
    setMessages([]);
    setCart(null);
    setLatestOrder(null);
    setUsualOrders([]);
    setActivePreview(null);
    setActiveReconfirmation(null);
  };

  if (loading) {
    return (
      <div className="center-note">
        <BrandLogo size={38} />
        <span>Loading Twiggy Genie…</span>
      </div>
    );
  }

  if (!user) {
    return <AuthView onSignedIn={setUser} />;
  }

  const cartCount = (cart?.items || []).reduce((sum, i) => sum + i.quantity, 0);
  const starters = getStarterPrompts(user);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-left">
          <div className="brand-inline">
            <BrandLogo size={30} />
            <strong>Twiggy Genie</strong>
          </div>
          <div className="profile-pills">
            <span className="pill">{user.city}</span>
            <span className="pill safe">{user.diet}</span>
            {user.allergens.length > 0 && (
              <span className="pill warn">No: {user.allergens.join(", ")}</span>
            )}
          </div>
        </div>
        <div className="topbar-actions">
          <button
            type="button"
            className="ghost-btn sm mobile-only"
            onClick={() => setMobileDrawer(true)}
          >
            Cart {cartCount > 0 ? `(${cartCount})` : ""}
          </button>
          <button
            type="button"
            className={`ghost-btn sm ${voiceEnabled ? "active-toggle" : ""}`}
            onClick={() => setVoiceEnabled((v) => !v)}
            title="Read Genie replies aloud"
          >
            {voiceEnabled ? "Voice on" : "Voice off"}
          </button>
          <button type="button" className="ghost-btn sm" onClick={handleNewChat}>
            New chat
          </button>
          <button
            type="button"
            className="ghost-btn sm"
            onClick={() => setShowProfile(true)}
          >
            Profile
          </button>
          <button type="button" className="ghost-btn sm" onClick={handleLogout}>
            Sign out
          </button>
        </div>
      </header>

      <main className="main-grid">
        <section className="chat-panel">
          <div className="message-list">
            {messages.length === 0 && (
              <div className="hero-empty">
                <BrandLogo size={48} />
                <h2>
                  {greeting.title}
                  {user.name ? `, ${user.name}` : ""}
                </h2>
                <p>{greeting.subtitle}</p>
                <div className="safety-strip">
                  Guardrails active: <strong>{user.diet}</strong>
                  {user.allergens.length > 0
                    ? ` · avoiding ${user.allergens.join(", ")}`
                    : ""}
                  {` · ${user.city} · ₹${user.default_budget} default budget`}
                </div>
                <div className="starter-grid">
                  {starters.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      className="starter-chip"
                      onClick={() => sendMessage(prompt)}
                    >
                      {prompt}
                    </button>
                  ))}
                  {usualOrders[0] && (
                    <button
                      type="button"
                      className="starter-chip usual"
                      onClick={() =>
                        sendMessage(
                          `Order my usual from ${usualOrders[0].restaurant_name} and preview it`
                        )
                      }
                    >
                      My usual from {usualOrders[0].restaurant_name}
                    </button>
                  )}
                </div>
              </div>
            )}

            {messages.map((m) => {
              if (m.role === "status") {
                return (
                  <div key={m.id} className="status-event">
                    <span className="status-event-dot" />
                    {m.text}
                  </div>
                );
              }
              return (
                <div key={m.id} className={`message-group ${m.role}`}>
                  <div className={`bubble ${m.role}`}>{m.text}</div>
                  {m.role === "assistant" && (
                    <>
                      <DishResults
                        calls={m.calls}
                        disabled={streaming}
                        onAddDish={(dish) =>
                          sendMessage(`Add ${dish.name} (${dish.dish_id}) to my cart`)
                        }
                      />
                      <ToolTrace calls={m.calls} />
                    </>
                  )}
                </div>
              );
            })}

            {streaming && (
              <div className="message-group assistant">
                <div className="bubble assistant typing-bubble">
                  <span className="typing-dots">
                    <i />
                    <i />
                    <i />
                  </span>
                  <span>{activeStep || "Thinking…"}</span>
                </div>
                <ToolTrace calls={liveTrace} />
              </div>
            )}

            <PreviewCard
              preview={activePreview}
              reconfirmation={activeReconfirmation}
              disabled={streaming}
              onConfirm={() => sendMessage("yes")}
              onEdit={() => {
                setActivePreview(null);
                setActiveReconfirmation(null);
                setInput("Actually, change my order: ");
              }}
            />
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
            {supportsVoiceIn && (
              <button
                type="button"
                className={`mic-btn ${listening ? "listening" : ""}`}
                onClick={toggleVoiceInput}
                disabled={streaming}
                title={listening ? "Stop listening" : "Voice order (speech in)"}
              >
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none">
                  <rect
                    x="9"
                    y="3"
                    width="6"
                    height="11"
                    rx="3"
                    stroke="currentColor"
                    strokeWidth="2"
                  />
                  <path
                    d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                </svg>
              </button>
            )}
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask in English or Hinglish — e.g. '300 ke andar spicy veg dinner'…"
              disabled={streaming}
            />
            <button
              className="primary-btn"
              type="submit"
              disabled={streaming || !input.trim()}
            >
              Send
            </button>
          </form>
        </section>

        <CartSidebar
          cart={cart}
          latestOrder={latestOrder}
          usualOrders={usualOrders}
          onClearCart={handleClearCart}
          onCancelOrder={handleCancelOrder}
          onReorder={(u) =>
            sendMessage(
              `Add my usual from ${u.restaurant_name}: ${u.items
                .map((i) => `${i.quantity}x ${i.dish_id} (${i.name})`)
                .join(", ")} and preview the order`
            )
          }
          busy={sidebarBusy || streaming}
          open={mobileDrawer}
          onClose={() => setMobileDrawer(false)}
        />
      </main>

      {mobileDrawer && (
        <div
          className="drawer-backdrop"
          onClick={() => setMobileDrawer(false)}
        />
      )}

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
