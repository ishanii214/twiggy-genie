const STEP_ORDER = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

const STEP_LABELS = {
  PLACED: "Order placed",
  ACCEPTED: "Restaurant accepted",
  PREPARING: "Preparing your food",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export default function CartSidebar({
  cart,
  latestOrder,
  usualOrders,
  onClearCart,
  onCancelOrder,
  onReorder,
  busy,
  open,
  onClose,
}) {
  const hasItems = cart && cart.items && cart.items.length > 0;
  const reachedCount =
    latestOrder?.timeline?.filter((s) => s.reached).length || 0;
  const totalSteps =
    latestOrder?.status === "CANCELLED" ? 1 : STEP_ORDER.length;
  const progressPct =
    latestOrder?.status === "CANCELLED"
      ? 100
      : Math.min(100, Math.round((Math.max(1, reachedCount) / totalSteps) * 100));

  return (
    <aside className={`sidebar ${open ? "mobile-open" : ""}`}>
      <div className="mobile-drawer-head">
        <strong>Cart & Orders</strong>
        <button type="button" className="ghost-btn sm" onClick={onClose}>
          Close
        </button>
      </div>

      <section className="side-card">
        <div className="side-head">
          <div className="side-title-row">
            <h3>Live cart</h3>
            {hasItems && (
              <span className="count-badge">
                {cart.items.reduce((sum, i) => sum + i.quantity, 0)}
              </span>
            )}
          </div>
          {hasItems && (
            <button
              type="button"
              className="link-btn"
              onClick={onClearCart}
              disabled={busy}
            >
              Clear
            </button>
          )}
        </div>

        {!hasItems ? (
          <div className="side-empty-box">
            <p className="side-empty">Your cart is empty.</p>
            <span>Ask Genie to find dishes or click + Add on any dish card.</span>
          </div>
        ) : (
          <>
            <div className="side-restaurant">{cart.restaurant_name}</div>
            <ul className="cart-list">
              {cart.items.map((item) => (
                <li key={item.dish_id}>
                  <span className="cart-item-label">
                    <span className="qty-pill">{item.quantity}×</span>
                    {item.name}
                  </span>
                  <span className="cart-line-price">₹{item.line_total}</span>
                </li>
              ))}
            </ul>
            <div className="cart-summary">
              <span>Estimated delivery</span>
              <span>{cart.eta_minutes} min</span>
            </div>
            <div className="cart-summary total">
              <span>Total</span>
              <span>₹{cart.total}</span>
            </div>
          </>
        )}

        {cart && (
          <div className="cart-limits">
            <span className="limit-chip ok">
              Diet: {cart.effective_diet === "nonveg" ? "Non-veg" : cart.effective_diet.charAt(0).toUpperCase() + cart.effective_diet.slice(1)}
            </span>
            {cart.effective_allergens?.length > 0 && (
              <span className="limit-chip warn">
                No: {cart.effective_allergens.map((a) => a.replaceAll("_", " ")).join(", ")}
              </span>
            )}
          </div>
        )}
      </section>

      {latestOrder && (
        <section className="side-card tracker-card">
          <div className="side-head">
            <h3>Live order</h3>
            <span
              className={`status-pill ${
                latestOrder.status === "CANCELLED"
                  ? "cancelled"
                  : latestOrder.status === "DELIVERED"
                    ? "delivered"
                    : "active"
              }`}
            >
              {latestOrder.status.replaceAll("_", " ")}
            </span>
          </div>

          <div className="tracker-progress-wrap">
            <div className="tracker-progress-track">
              <div
                className={`tracker-progress-fill ${
                  latestOrder.status === "CANCELLED" ? "cancelled" : ""
                }`}
                style={{ width: `${progressPct}%` }}
              />
            </div>
            {latestOrder.status !== "CANCELLED" && (
              <span
                className="tracker-rider"
                style={{ left: `calc(${progressPct}% - 10px)` }}
                aria-hidden="true"
              >
                <svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor">
                  <path d="M5 17a3 3 0 1 0 2.83-4H10l2-4h3l1 2h2a2 2 0 0 1 2 2v1h-1a3 3 0 1 0-5.83 1H9.83A3 3 0 0 0 5 17Zm0 1a1 1 0 1 1 0-2 1 1 0 0 1 0 2Zm12 0a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z" />
                </svg>
              </span>
            )}
          </div>

          <div className="side-restaurant">{latestOrder.restaurant_name}</div>
          <div className="cart-summary">
            <span>Order</span>
            <code className="mono-chip">{latestOrder.order_id}</code>
          </div>
          <div className="cart-summary">
            <span>Total · ETA</span>
            <span>
              ₹{latestOrder.total} · {latestOrder.eta_minutes} min
            </span>
          </div>

          {latestOrder.timeline?.length > 0 && (
            <ul className="timeline-list">
              {latestOrder.timeline.map((step) => {
                const isCurrent =
                  step.reached && step.status === latestOrder.status;
                return (
                  <li
                    key={step.status}
                    className={`timeline-step ${step.reached ? "reached" : ""} ${
                      isCurrent && latestOrder.status !== "DELIVERED" && latestOrder.status !== "CANCELLED"
                        ? "current"
                        : ""
                    } ${step.status === "CANCELLED" ? "cancelled" : ""}`}
                  >
                    <span>{STEP_LABELS[step.status] || step.status}</span>
                  </li>
                );
              })}
            </ul>
          )}

          {latestOrder.can_cancel && (
            <button
              type="button"
              className="ghost-btn danger-outline full"
              disabled={busy}
              onClick={() => onCancelOrder(latestOrder.order_id)}
            >
              Cancel order
            </button>
          )}
        </section>
      )}

      {usualOrders && usualOrders.length > 0 && (
        <section className="side-card">
          <div className="side-head">
            <h3>Your usual</h3>
            <span className="pill subtle">Memory</span>
          </div>
          <div className="usual-list">
            {usualOrders.map((u) => (
              <div key={u.restaurant_id} className="usual-card">
                <div className="usual-top">
                  <strong>{u.restaurant_name}</strong>
                  <span className="usual-count">{u.order_count}×</span>
                </div>
                <div className="usual-items">
                  {u.items.map((it) => `${it.quantity}× ${it.name}`).join(", ")}
                </div>
                <div className="usual-bottom">
                  <span>₹{u.last_total}</span>
                  <button
                    type="button"
                    className="add-pill-btn"
                    disabled={busy}
                    onClick={() => onReorder(u)}
                  >
                    Reorder
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </aside>
  );
}
