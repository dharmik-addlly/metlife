export default function Spinner({ size = 44, className = "" }) {
  if (size <= 20) {
    return (
      <span
        aria-hidden="true"
        className={`orb-sm ${className}`}
        style={{ "--orb-size": `${size}px` }}
      />
    );
  }

  return (
    <span
      aria-hidden="true"
      className={`orb ${className}`}
      style={{
        "--orb-size": `${size}px`,
        "--orb-stroke": `${size >= 40 ? 3 : 2}px`,
      }}
    >
      <span className="orb__ring" />
    </span>
  );
}
