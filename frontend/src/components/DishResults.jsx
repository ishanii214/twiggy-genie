function extractDishes(calls) {
  if (!calls || calls.length === 0) return [];
  const items = [];
  const seen = new Set();

  for (const call of calls) {
    if (call.is_error || !call.result || typeof call.result !== "object") continue;

    if (call.name === "search_restaurants") {
      for (const rest of call.result.restaurants || []) {
        for (const dish of (rest.matching_dishes || []).slice(0, 2)) {
          if (seen.has(dish.dish_id)) continue;
          seen.add(dish.dish_id);
          items.push({ ...dish, restaurant_name: rest.name });
        }
      }
    } else if (call.name === "get_menu") {
      const restName = call.result.restaurant?.name || "";
      for (const dish of (call.result.dishes || []).slice(0, 6)) {
        if (seen.has(dish.dish_id)) continue;
        seen.add(dish.dish_id);
        items.push({ ...dish, restaurant_name: restName });
      }
    }
  }
  return items.slice(0, 6);
}

function SpiceMeter({ level }) {
  const filled = Math.max(0, Math.min(5, Number(level) || 0));
  if (filled === 0) {
    return <span className="dish-meta-tag mild">Mild</span>;
  }
  return (
    <span className="spice-meter" title={`Spice level ${filled}/5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <span key={n} className={n <= filled ? "spice-dot on" : "spice-dot"} />
      ))}
    </span>
  );
}

export default function DishResults({ calls, onAddDish, disabled }) {
  const dishes = extractDishes(calls);
  if (dishes.length === 0) return null;

  return (
    <div className="dish-grid">
      {dishes.map((dish) => (
        <div key={dish.dish_id} className="dish-card">
          <div className="dish-card-top">
            <div className="dish-indicators">
              <span
                className={`diet-mark ${dish.veg_type}`}
                title={dish.veg_type}
              />
              {dish.jain_friendly && <span className="jain-pill">Jain</span>}
              <code className="dish-id">{dish.dish_id}</code>
            </div>
            <span className="dish-price">₹{dish.price}</span>
          </div>

          <div className="dish-name">{dish.name}</div>
          {dish.restaurant_name && (
            <div className="dish-rest">{dish.restaurant_name}</div>
          )}

          <div className="dish-card-bottom">
            <div className="dish-stats">
              <span>{dish.eta_minutes} min</span>
              <span className="dot-sep">·</span>
              <SpiceMeter level={dish.spice_level} />
            </div>
            <button
              type="button"
              className="add-pill-btn"
              disabled={disabled}
              onClick={() => onAddDish(dish)}
            >
              + Add
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
