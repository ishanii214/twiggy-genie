const PIECES = Array.from({ length: 24 }, (_, idx) => ({
  id: idx,
  left: `${(idx * 4.3 + (idx % 3) * 2) % 98}%`,
  delay: `${(idx % 6) * 0.07}s`,
  duration: `${1.5 + (idx % 4) * 0.25}s`,
  color: ["#f2a541", "#fbbf24", "#10b981", "#fef3c7", "#fb923c"][idx % 5],
  rotate: `${(idx * 47) % 360}deg`,
}));

export default function ConfettiBurst({ active }) {
  if (!active) return null;
  return (
    <div className="confetti-layer" aria-hidden="true">
      {PIECES.map((p) => (
        <span
          key={p.id}
          className="confetti-piece"
          style={{
            left: p.left,
            background: p.color,
            animationDelay: p.delay,
            animationDuration: p.duration,
            transform: `rotate(${p.rotate})`,
          }}
        />
      ))}
    </div>
  );
}
