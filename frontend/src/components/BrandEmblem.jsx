// Fine-dining gold line-art emblem (plate, fork, knife & sprig) inspired by dark luxury themes.

export function PlateEmblem({ size = 56 }) {
  return (
    <svg
      viewBox="0 0 64 64"
      width={size}
      height={size}
      fill="none"
      className="plate-emblem"
      aria-hidden="true"
    >
      <circle cx="32" cy="34" r="16" stroke="currentColor" strokeWidth="1.8" />
      <circle cx="32" cy="34" r="11" stroke="currentColor" strokeWidth="1.2" opacity="0.65" />
      {/* Fork */}
      <path
        d="M10 18v12m3-12v12m-6-12v12c0 3 6 3 6 0M10 32v18"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Knife */}
      <path
        d="M54 18c-4 3-5 8-5 14h5V18Zm0 14v18"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Botanical sprig */}
      <path
        d="M27 17c5-6 11-7 16-5-2 6-7 10-14 10"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M28 21c3-4 8-7 13-8"
        stroke="currentColor"
        strokeWidth="1.2"
        strokeLinecap="round"
        opacity="0.7"
      />
    </svg>
  );
}

export function BrandMark({ size = 32 }) {
  return (
    <span className="brand-mark" style={{ width: size, height: size }}>
      <svg viewBox="0 0 24 24" width={size * 0.58} height={size * 0.58} fill="none">
        <path
          d="M12 3.2c-2.9 3.1-5.8 6-5.8 9.8a5.8 5.8 0 0 0 11.6 0c0-3.8-2.9-6.7-5.8-9.8Z"
          fill="#120d06"
        />
        <path
          d="M12 10.6c-1.2 1.2-2.2 2.3-2.2 3.7a2.2 2.2 0 1 0 4.4 0c0-1.4-1-2.5-2.2-3.7Z"
          fill="#fff4de"
        />
      </svg>
    </span>
  );
}
