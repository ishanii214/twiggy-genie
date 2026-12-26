import { useEffect, useState } from "react";

function useCountdown(expiresAt) {
  const [label, setLabel] = useState("");
  useEffect(() => {
    if (!expiresAt) {
      setLabel("");
      return;
    }
    const update = () => {
      const ms = new Date(expiresAt).getTime() - Date.now();
      if (ms <= 0) {
        setLabel("Expired");
        return;
      }
      const totalSec = Math.floor(ms / 1000);
      const mins = Math.floor(totalSec / 60);
      const secs = totalSec % 60;
      setLabel(`${mins}:${String(secs).padStart(2, "0")} left`);
    };
    update();
    const timer = setInterval(update, 1000);
    return () => clearInterval(timer);
  }, [expiresAt]);
  return label;
}

export default function PreviewCard({
  preview,
  reconfirmation,
  onConfirm,
  onEdit,
  disabled,
}) {
  const expiresAt = reconfirmation?.expires_at || preview?.expires_at;
  const countdown = useCountdown(expiresAt);

  if (!preview && !reconfirmation) return null;

  const isSecondStep = Boolean(reconfirmation);
  const cart = preview?.cart;
  const total = reconfirmation?.total ?? cart?.total ?? 0;
  const budget = preview?.default_budget || 0;
  const warnings = preview?.warnings || [];
  const budgetPct = budget > 0 ? Math.min(100, Math.round((total / budget) * 100)) : 0;
  const overBudget = budget > 0 && total > budget;
  const isHighValue = isSecondStep || total > 2000;

  return (
    <div className={`preview-card ${isSecondStep ? "danger" : ""}`}>
      <div className="preview-head">
        <div>
          <span className={`preview-kicker ${isSecondStep ? "err" : ""}`}>
            {isSecondStep ? "Step 2 of 2 · High-value check" : "Step 1 of 2 · Review bill"}
          </span>
          <h4>
            {isSecondStep ? "Confirm total one more time" : "Order preview"}
          </h4>
        </div>
        <div className="preview-total-box">
          <span className="preview-total">₹{total}</span>
          {countdown && <span className="preview-timer">{countdown}</span>}
        </div>
      </div>

      {isSecondStep && (
        <p className="preview-note strong">
          This order is above <strong>₹2,000</strong>. No order has been placed yet.
          Please confirm <strong>₹{total}</strong> again to proceed.
        </p>
      )}

      {!isSecondStep && cart && (
        <>
          <div className="preview-meta">
            <strong>{cart.restaurant_name}</strong>
            <span>ETA ~{cart.eta_minutes} min</span>
          </div>
          <ul className="preview-items">
            {cart.items.map((item) => (
              <li key={item.dish_id}>
                <span>
                  <span className="qty-pill">{item.quantity}×</span>
                  {item.name}
                </span>
                <strong>₹{item.line_total}</strong>
              </li>
            ))}
          </ul>
          <div className="preview-divider" />
          <div className="preview-address">
            <span>Deliver to</span>
            <strong>{preview.delivery_address}</strong>
          </div>
        </>
      )}

      {budget > 0 && (
        <div className="budget-meter">
          <div className="budget-meter-top">
            <span>Default budget</span>
            <span className={overBudget ? "text-warn" : "text-ok"}>
              ₹{total} / ₹{budget}
            </span>
          </div>
          <div className="budget-track">
            <div
              className={`budget-fill ${isHighValue ? "danger" : overBudget ? "warn" : "ok"}`}
              style={{ width: `${budgetPct}%` }}
            />
          </div>
        </div>
      )}

      {warnings.length > 0 && (
        <ul className="preview-warnings">
          {warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}

      <div className="preview-actions">
        <button
          type="button"
          className="ghost-btn"
          disabled={disabled}
          onClick={onEdit}
        >
          Change order
        </button>
        <button
          type="button"
          className={`primary-btn ${isSecondStep ? "danger-btn" : ""}`}
          disabled={disabled || countdown === "Expired"}
          onClick={onConfirm}
        >
          {isSecondStep ? `Confirm ₹${total} & place` : "Yes, place order"}
        </button>
      </div>
    </div>
  );
}
