export default function PreviewCard({ preview, reconfirmation, onConfirm, disabled }) {
  if (!preview && !reconfirmation) return null;

  const isSecondStep = Boolean(reconfirmation);
  const cart = preview?.cart;
  const total = reconfirmation?.total ?? cart?.total ?? 0;
  const warnings = preview?.warnings || [];

  return (
    <div className={isSecondStep ? "preview-card danger" : "preview-card"}>
      <div className="preview-head">
        <strong>
          {isSecondStep ? "Second confirmation required" : "Order preview"}
        </strong>
        <span className="preview-total">₹{total}</span>
      </div>

      {isSecondStep && (
        <p className="preview-note">
          This order is above ₹2,000. No order has been placed yet. Confirm the total
          of <strong>₹{total}</strong> once more to place it.
        </p>
      )}

      {!isSecondStep && cart && (
        <>
          <div className="preview-meta">
            <span>{cart.restaurant_name}</span>
            <span>ETA {cart.eta_minutes} min</span>
          </div>
          <ul className="preview-items">
            {cart.items.map((item) => (
              <li key={item.dish_id}>
                <span>
                  {item.quantity} × {item.name}
                </span>
                <span>₹{item.line_total}</span>
              </li>
            ))}
          </ul>
          <div className="preview-address">
            Deliver to: <strong>{preview.delivery_address}</strong>
          </div>
        </>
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
          className="primary-btn"
          disabled={disabled}
          onClick={onConfirm}
        >
          {isSecondStep ? `Confirm ₹${total} and place order` : "Yes, place order"}
        </button>
      </div>
    </div>
  );
}
