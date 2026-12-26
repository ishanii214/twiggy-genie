import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, streamChatMessage, streamOrderTracking, transcribeAudio } from "./api.js";
import { BrandMark, PlateEmblem } from "./components/BrandEmblem.jsx";
import CartSidebar from "./components/CartSidebar.jsx";
import ConfettiBurst from "./components/ConfettiBurst.jsx";
import DishResults from "./components/DishResults.jsx";
import McpModal from "./components/McpModal.jsx";
import PreviewCard from "./components/PreviewCard.jsx";
import RichText from "./components/RichText.jsx";
import SecurityModal from "./components/SecurityModal.jsx";
import ToolTrace from "./components/ToolTrace.jsx";

const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
const DIETS = [
  { value: "jain", label: "Jain" },
  { value: "veg", label: "Veg" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-veg" },
];
const DIET_LABELS = Object.fromEntries(DIETS.map((d) => [d.value, d.label]));
const ALLERGENS = [
  { value: "dairy", label: "Dairy" },
  { value: "egg", label: "Egg" },
  { value: "fish", label: "Fish" },
  { value: "gluten", label: "Gluten" },
  { value: "peanut", label: "Peanut" },
  { value: "shellfish", label: "Shellfish" },
  { value: "soy", label: "Soy" },
  { value: "tree_nut", label: "Tree nut" },
];
const formatAllergen = (value) => value.replaceAll("_", " ");

const LANGUAGES = [
  { code: "auto", label: "Any language", tts: "en-IN", promptName: "auto" },
  { code: "en-IN", label: "English", tts: "en-IN", promptName: "English" },
  { code: "hi-Latn", label: "Hinglish", tts: "en-IN", promptName: "Hinglish (Romanized Hindi-English)" },
  { code: "hi-IN", label: "हिन्दी (Hindi)", tts: "hi-IN", promptName: "Hindi" },
  { code: "te-IN", label: "తెలుగు (Telugu)", tts: "te-IN", promptName: "Telugu" },
  { code: "ta-IN", label: "தமிழ் (Tamil)", tts: "ta-IN", promptName: "Tamil" },
  { code: "kn-IN", label: "ಕನ್ನಡ (Kannada)", tts: "kn-IN", promptName: "Kannada" },
  { code: "ml-IN", label: "മലയാളം (Malayalam)", tts: "ml-IN", promptName: "Malayalam" },
  { code: "bn-IN", label: "বাংলা (Bengali)", tts: "bn-IN", promptName: "Bengali" },
  { code: "mr-IN", label: "मराठी (Marathi)", tts: "mr-IN", promptName: "Marathi" },
  { code: "gu-IN", label: "ગુજરાતી (Gujarati)", tts: "gu-IN", promptName: "Gujarati" },
  { code: "pa-IN", label: "ਪੰਜਾਬੀ (Punjabi)", tts: "pa-IN", promptName: "Punjabi" },
  { code: "ur-PK", label: "اردو (Urdu)", tts: "ur-PK", promptName: "Urdu" },
  { code: "es-ES", label: "Español", tts: "es-ES", promptName: "Spanish" },
  { code: "fr-FR", label: "Français", tts: "fr-FR", promptName: "French" },
  { code: "de-DE", label: "Deutsch", tts: "de-DE", promptName: "German" },
  { code: "ja-JP", label: "日本語", tts: "ja-JP", promptName: "Japanese" },
  { code: "ar-SA", label: "العربية", tts: "ar-SA", promptName: "Arabic" },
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

const SHOWCASE_CARDS = [
  {
    image: "/images/hero-thali.jpg",
    title: "Crispy Masala Dosa",
    tag: "Veg · South Indian",
    note: "Verified peanut-free in 18 min",
  },
  {
    image: "/images/hero-biryani.jpg",
    title: "Saffron Paneer Biryani",
    tag: "120+ Restaurants",
    note: "Hard guardrails across 6 cities",
  },
  {
    image: "/images/hero-curry.jpg",
    title: "Paneer Butter Masala",
    tag: "2-Step Checkout",
    note: "Explicit yes · ₹2k re-confirm",
  },
];

function getTimeGreeting() {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 11) {
    return { title: "Good morning", subtitle: "Start the day with something warm and safe." };
  }
  if (hour >= 11 && hour < 16) {
    return { title: "Good afternoon", subtitle: "Curated lunch spots filtered strictly for you." };
  }
  if (hour >= 16 && hour < 19) {
    return { title: "Evening cravings", subtitle: "Crispy snacks and chai-time plates nearby." };
  }
  if (hour >= 19 && hour < 23) {
    return { title: "Good evening", subtitle: "What should Genie order for dinner tonight?" };
  }
  return { title: "Late-night bites", subtitle: "Open kitchens only, checked against your diet." };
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
  const [activeSlide, setActiveSlide] = useState(0);

  useEffect(() => {
    const id = setInterval(() => {
      setActiveSlide((prev) => (prev + 1) % SHOWCASE_CARDS.length);
    }, 4200);
    return () => clearInterval(id);
  }, []);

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
          <BrandMark size={36} />
          <div>
            <strong>Twiggy Genie</strong>
            <span>Fine dining meets remote MCP</span>
          </div>
        </div>

        <div className="hero-collage">
          {SHOWCASE_CARDS.map((card, idx) => (
            <button
              key={card.title}
              type="button"
              className={`collage-card card-${idx} ${activeSlide === idx ? "active" : ""}`}
              onClick={() => setActiveSlide(idx)}
            >
              <img src={card.image} alt={card.title} />
              <div className="collage-shade">
                <span className="collage-tag">{card.tag}</span>
                <strong>{card.title}</strong>
                <span className="collage-note">{card.note}</span>
              </div>
            </button>
          ))}
        </div>

        <div className="hero-bottom">
          <h1>Welcome to Twiggy Genie</h1>
          <p>
            Order in plain English or Hinglish from our chat, Claude, or Cursor.
            Allergens, diets, and spending caps are enforced in server code on every call.
          </p>
          <div className="slide-dots">
            {SHOWCASE_CARDS.map((c, idx) => (
              <button
                key={c.title}
                type="button"
                aria-label={c.title}
                className={activeSlide === idx ? "slide-dot active" : "slide-dot"}
                onClick={() => setActiveSlide(idx)}
              />
            ))}
          </div>
        </div>
      </section>

      <section className="auth-form-pane">
        <form className="auth-card" onSubmit={submit}>
          <div className="auth-card-head">
            <PlateEmblem size={58} />
            <h2>{mode === "login" ? "Welcome Back" : "Create Account"}</h2>
            <p className="subtitle">
              {mode === "login" ? (
                <>
                  Sign in to continue ordering safely — or{" "}
                  <button
                    type="button"
                    className="inline-link"
                    onClick={() => setMode("signup")}
                  >
                    create a new account
                  </button>
                </>
              ) : (
                <>
                  Set your dietary guardrails once — already registered?{" "}
                  <button
                    type="button"
                    className="inline-link"
                    onClick={() => setMode("login")}
                  >
                    sign in
                  </button>
                </>
              )}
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
                      <option key={d.value} value={d.value}>
                        {d.label}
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
                      key={item.value}
                      type="button"
                      className={allergens.includes(item.value) ? "chip selected" : "chip"}
                      onClick={() => toggleAllergen(item.value)}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}

          {error && <p className="error-text">{error}</p>}
          <button className="primary-btn lg pill-cta" type="submit" disabled={busy}>
            {busy
              ? "Please wait…"
              : mode === "login"
                ? "Sign in"
                : "Get started"}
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
        role="dialog"
        aria-modal="true"
        aria-label="Delivery and diet profile"
        onSubmit={save}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head-row">
          <div>
            <span className="modal-kicker">Safety Guardrails</span>
            <h2>Delivery & diet profile</h2>
          </div>
          <button type="button" className="icon-close" onClick={onClose} aria-label="Close">
            ×
          </button>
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
                <option key={d.value} value={d.value}>
                  {d.label}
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
                key={item.value}
                type="button"
                className={allergens.includes(item.value) ? "chip selected" : "chip"}
                onClick={() => toggleAllergen(item.value)}
              >
                {item.label}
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
  const [showMcp, setShowMcp] = useState(false);
  const [showSecurity, setShowSecurity] = useState(false);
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
  const [language, setLanguage] = useState("auto");
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [voiceError, setVoiceError] = useState("");
  const [celebrate, setCelebrate] = useState(false);
  const lastStatusRef = useRef(null);
  const mayHaveOrdersRef = useRef(true);
  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const recordTimerRef = useRef(null);
  const recognitionRef = useRef(null);
  const endRef = useRef(null);

  const activeLang = useMemo(
    () => LANGUAGES.find((l) => l.code === language) || LANGUAGES[0],
    [language]
  );
  const greeting = useMemo(() => getTimeGreeting(), []);

  const refreshSidebar = useCallback(async ({ forceOrders = false } = {}) => {
    try {
      setCart(await api.getCart());
    } catch {
      // Ignore transient cart fetch errors.
    }
    if (forceOrders || mayHaveOrdersRef.current) {
      try {
        const order = await api.latestOrder();
        setLatestOrder(order);
        mayHaveOrdersRef.current = true;
        lastStatusRef.current = `${order.order_id}:${order.status}`;
      } catch (err) {
        if (err.status === 404) {
          mayHaveOrdersRef.current = false;
        }
        setLatestOrder(null);
      }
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

  // Single SSE connection per order from PLACED to DELIVERED (1 DB read).
  const activeOrderId = latestOrder?.order_id;
  const activeOrderDone =
    latestOrder?.status === "DELIVERED" || latestOrder?.status === "CANCELLED";
  useEffect(() => {
    if (!activeOrderId || activeOrderDone) {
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
  }, [activeOrderId, activeOrderDone]);

  const speak = useCallback(
    (text) => {
      if (!voiceEnabled || typeof window === "undefined" || !window.speechSynthesis) return;
      try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = activeLang.tts || "en-IN";
        window.speechSynthesis.speak(utter);
      } catch {
        // Ignore speech synthesis errors.
      }
    },
    [voiceEnabled, activeLang]
  );

  const sendMessage = async (textToSend) => {
    const text = textToSend.trim();
    if (!text || !sessionId || streaming) return;
    setInput("");
    setChatError("");
    setVoiceError("");
    setStreaming(true);
    setActiveStep("Understanding request…");
    setLiveTrace([]);

    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: "user", text },
    ]);

    const turnCalls = [];
    let placedThisTurn = false;
    try {
      await streamChatMessage(
        sessionId,
        text,
        (event) => {
          if (event.type === "tool_call") {
            setActiveStep(ACTIVE_STEP_LABELS[event.name] || `Calling ${event.name}…`);
          } else if (event.type === "tool_result") {
            turnCalls.push(event);
            setLiveTrace([...turnCalls]);
            if (event.name === "add_to_cart" && !event.is_error) {
              if (event.result?.cart) {
                setCart(event.result.cart);
              }
              setActivePreview(null);
              setActiveReconfirmation(null);
            } else if (event.name === "preview_order" && event.is_error) {
              setActivePreview(null);
              setActiveReconfirmation(null);
            }
          } else if (event.type === "preview") {
            setActivePreview(event.preview);
            setActiveReconfirmation(null);
          } else if (event.type === "reconfirmation") {
            setActiveReconfirmation(event.placement);
          } else if (event.type === "order_placed") {
            placedThisTurn = true;
            setActivePreview(null);
            setActiveReconfirmation(null);
            setCelebrate(true);
            setTimeout(() => setCelebrate(false), 2600);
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
        },
        activeLang.promptName
      );
    } catch (err) {
      setChatError(err.message);
    } finally {
      setStreaming(false);
      setActiveStep("");
      await refreshSidebar({ forceOrders: placedThisTurn });
    }
  };

  const stopMediaTracks = () => {
    if (recordTimerRef.current) {
      clearInterval(recordTimerRef.current);
      recordTimerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  };

  const startWebSpeechFallback = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      setVoiceError(
        "Voice input isn't supported in this browser. Try Chrome/Edge or press Win+H for dictation."
      );
      return;
    }
    const rec = new SR();
    rec.lang = activeLang.tts || "en-IN";
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      let transcript = "";
      let isFinal = false;
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        transcript += event.results[i][0].transcript;
        if (event.results[i].isFinal) isFinal = true;
      }
      if (transcript) setInput(transcript);
      if (isFinal && transcript.trim()) {
        setListening(false);
        sendMessage(transcript);
      }
    };
    rec.onerror = (event) => {
      setListening(false);
      const msgs = {
        "not-allowed": "Microphone permission denied — allow mic access in your browser bar.",
        "service-not-allowed": "Microphone service blocked by browser settings.",
        "audio-capture": "No microphone found. Check your audio input device.",
        "no-speech": "No speech detected — tap the mic and speak closer.",
        network: "Browser speech service failed (network error). Try typing or allowing server voice.",
      };
      setVoiceError(msgs[event.error] || `Voice error: ${event.error}`);
    };
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const toggleVoiceInput = async () => {
    setVoiceError("");
    if (transcribing) return;

    // Stop active recording -> transcribe via Gemini/Whisper backend.
    if (listening) {
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        recorderRef.current.stop();
        return;
      }
      if (recognitionRef.current) {
        recognitionRef.current.stop();
        setListening(false);
        return;
      }
    }

    // Prefer MediaRecorder + server transcription (works across browsers & ALL world languages).
    if (typeof window !== "undefined" && navigator.mediaDevices?.getUserMedia && window.MediaRecorder) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        streamRef.current = stream;
        const preferred = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
        const mimeType = preferred.find((m) => MediaRecorder.isTypeSupported?.(m)) || "";
        const recorder = mimeType
          ? new MediaRecorder(stream, { mimeType })
          : new MediaRecorder(stream);

        chunksRef.current = [];
        recorder.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
        };
        recorder.onstop = async () => {
          stopMediaTracks();
          setListening(false);
          const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
          chunksRef.current = [];
          if (blob.size < 400) {
            setVoiceError("Recording was too short — tap the mic, speak, then tap again to send.");
            return;
          }
          setTranscribing(true);
          try {
            const transcript = await transcribeAudio(blob, activeLang.promptName);
            if (!transcript.trim()) {
              setVoiceError("No clear speech detected — please try again closer to the mic.");
              return;
            }
            setInput(transcript);
            await sendMessage(transcript);
          } catch (err) {
            setVoiceError(err.message || "Could not transcribe audio.");
          } finally {
            setTranscribing(false);
          }
        };

        recorderRef.current = recorder;
        setRecordSeconds(0);
        setListening(true);
        recorder.start();
        recordTimerRef.current = setInterval(() => {
          setRecordSeconds((s) => s + 1);
        }, 1000);
      } catch (err) {
        stopMediaTracks();
        setListening(false);
        if (err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError") {
          setVoiceError("Microphone access denied — allow microphone permission in your browser.");
        } else if (err?.name === "NotFoundError" || err?.name === "DevicesNotFoundError") {
          setVoiceError("No microphone detected. Please connect a mic or press Win+H to dictate.");
        } else {
          startWebSpeechFallback();
        }
      }
      return;
    }

    startWebSpeechFallback();
  };

  useEffect(() => {
    return () => {
      stopMediaTracks();
      if (recognitionRef.current) {
        try { recognitionRef.current.stop(); } catch {}
      }
    };
  }, []);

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
    mayHaveOrdersRef.current = true;
    lastStatusRef.current = null;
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
        <PlateEmblem size={58} />
        <span>Preparing your table…</span>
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
      <ConfettiBurst active={celebrate} />

      <header className="topbar">
        <div className="topbar-left">
          <div className="brand-inline">
            <BrandMark size={30} />
            <strong>Twiggy Genie</strong>
          </div>
          <div className="profile-pills">
            <span className="pill">{user.city}</span>
            <span className="pill safe">{DIET_LABELS[user.diet] || user.diet}</span>
            {user.allergens.length > 0 && (
              <span className="pill warn">
                No: {user.allergens.map(formatAllergen).join(", ")}
              </span>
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
            className="ghost-btn sm accent-outline"
            onClick={() => setShowMcp(true)}
          >
            Use your AI
          </button>
          <button
            type="button"
            className="ghost-btn sm"
            onClick={() => setShowSecurity(true)}
          >
            Security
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
                <div className="empty-gallery">
                  {SHOWCASE_CARDS.map((card) => (
                    <div key={card.title} className="empty-photo">
                      <img src={card.image} alt={card.title} />
                    </div>
                  ))}
                </div>
                <h2>
                  {greeting.title}
                  {user.name ? `, ${user.name}` : ""}
                </h2>
                <p>{greeting.subtitle}</p>
                <div className="safety-strip">
                  Guardrails active: <strong>{DIET_LABELS[user.diet] || user.diet}</strong>
                  {user.allergens.length > 0
                    ? ` · avoiding ${user.allergens.map(formatAllergen).join(", ")}`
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
                  <div className={`bubble ${m.role}`}>
                    {m.role === "assistant" ? <RichText text={m.text} /> : m.text}
                  </div>
                  {m.role === "assistant" && (
                    <>
                      <DishResults
                        calls={m.calls}
                        assistantText={m.text}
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
                {liveTrace.length > 0 && (
                  <div className="live-step-pills">
                    {liveTrace.map((t, i) => (
                      <span
                        key={i}
                        className={`live-step-chip ${t.is_error ? "err" : "ok"}`}
                      >
                        {t.is_error ? "✕" : "✓"} {t.name.replaceAll("_", " ")}
                      </span>
                    ))}
                  </div>
                )}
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
          {voiceError && (
            <div className="voice-banner error">
              <span>{voiceError}</span>
              <button
                type="button"
                className="banner-dismiss"
                onClick={() => setVoiceError("")}
              >
                ×
              </button>
            </div>
          )}
          {(listening || transcribing) && (
            <div className="voice-banner active">
              <span className="status-event-dot" />
              <span>
                {transcribing
                  ? "Transcribing your voice…"
                  : `Listening (${Math.floor(recordSeconds / 60)}:${String(recordSeconds % 60).padStart(2, "0")}) — tap mic again to send`}
              </span>
            </div>
          )}

          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
          >
            <button
              type="button"
              className={`mic-btn ${listening ? "listening" : ""} ${transcribing ? "busy" : ""}`}
              onClick={toggleVoiceInput}
              disabled={streaming || transcribing}
              aria-label={listening ? "Stop recording and send" : "Speak your order"}
              title={
                transcribing
                  ? "Transcribing…"
                  : listening
                    ? "Tap to stop & transcribe"
                    : "Voice order — speak in any language"
              }
            >
              {listening ? (
                <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
                  <rect x="6" y="6" width="12" height="12" rx="3" />
                </svg>
              ) : (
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
              )}
            </button>
            <select
              className="lang-select"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              aria-label="Preferred language"
              title="Voice & reply language (supports any language)"
              disabled={streaming || listening || transcribing}
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask or speak in any language — English, हिन्दी, తెలుగు, தமிழ், Español…"
              disabled={streaming || transcribing}
            />
            <button
              className="primary-btn pill-cta"
              type="submit"
              disabled={streaming || transcribing || !input.trim()}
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

      {showMcp && <McpModal user={user} onClose={() => setShowMcp(false)} />}

      {showSecurity && <SecurityModal onClose={() => setShowSecurity(false)} />}
    </div>
  );
}
