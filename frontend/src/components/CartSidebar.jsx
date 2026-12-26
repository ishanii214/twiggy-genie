export default function CartSidebar({ cart, latestOrder, onClearCart, onCancelOrder, busy }) {
  const hasItems = cart && cart.items && cart.items.length > 0;

  return (
    <aside className="sidebar">
      <section className="side-card">
        <div className="side-head">
          <h3>Live cart</h3>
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
          <p className="side-empty">Your cart is empty.</p>
        ) : (
          <>
            <div className="side-restaurant">{cart.restaurant_name}</div>
            <ul className="cart-list">
              {cart.items.map((item) => (
                <li key={item.dish_id}>
                  <span>
                    {item.quantity} × {item.name}
                  </span>
                  <span>₹{item.line_total}</span>
                </li>
              ))}
            </ul>
            <div className="cart-summary">
              <span>ETA</span>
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
            <span>Diet: {cart.effective_diet}</span>
            {cart.effective_allergens?.length > 0 && (
              <span>Avoid: {cart.effective_allergens.join(", ")}</span>
            )}
          </div>
        )}
      </section>

      {latestOrder && (
        <section className="side-card">
          <div className="side-head">
            <h3>Latest order</h3>
            <span className="pill">{latestOrder.status}</span>
          </div>
          <div className="side-restaurant">{latestOrder.restaurant_name}</div>
          <div className="cart-summary">
            <span>Order ID</span>
            <code>{latestOrder.order_id}</code>
          </div>
          <div className="cart-summary">
            <span>Total</span>
            <span>₹{latestOrder.total}</span>
          </div>
          <div className="cart-summary">
            <span>ETA</span>
            <span>{latestOrder.eta_minutes} min</span>
          </div>
          {latestOrder.timeline?.length > 0 && (
            <ul className="timeline-list">
              {latestOrder.timeline.map((step) => (
                <li
                  key={step.status}
                  className={step.reached ? "timeline-step reached" : "timeline-step"}
                >
                  <span>{step.status.replaceAll("_", " ")}</span>
                </li>
              ))}
            </ul>
          )}
          {latestOrder.can_cancel && (
            <button
              type="button"
              className="ghost-btn full"
              disabled={busy}
              onClick={() => onCancelOrder(latestOrder.order_id)}
            >
              Cancel order
            </button>
          )}
        </section>
      )}
    </aside>
  );
}
