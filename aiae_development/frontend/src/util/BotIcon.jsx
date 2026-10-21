/**
 * AIAE's mark: a small robot with a visor, ears and a live antenna.
 *
 * Every colour is a theme token: the body is the AI accent and the visor is the
 * theme's darkest neutral, so the bot takes on whatever theme is chosen and
 * holds its contrast in both modes.
 *
 * Drawn in one flat colour, the theme's AI accent, so it reads as AIAE wherever it sits: at the
 * heart of the loader, at the head of the conversation, beside each reply. The
 * eyes blink and the antenna pulses on their own; `animated={false}` holds it
 * still for places where that would be a distraction.
 */
export default function BotIcon({
  className = "h-5 w-5",
  animated = true,
  ...props
}) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      focusable="false"
      className={`bot ${animated ? "bot--live" : ""} ${className}`}
      {...props}
    >
      <path
        d="M16 7.5V4.2"
        stroke="var(--solid-ai)"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <circle className="bot__antenna" cx="16" cy="3" r="1.9" fill="var(--ai-500)" />

      <rect x="1.5" y="13.5" width="4" height="8" rx="2" fill="var(--solid-ai)" />
      <rect x="26.5" y="13.5" width="4" height="8" rx="2" fill="var(--solid-ai)" />

      <rect x="4.5" y="7.5" width="23" height="19" rx="7.5" fill="var(--solid-ai)" />
      <rect x="8" y="12" width="16" height="10.5" rx="5.25" fill="var(--bot-visor)" fillOpacity="0.92" />
      <rect className="bot__eye" x="11.4" y="15" width="3.3" height="4.5" rx="1.65" fill="#fff" />
      <rect className="bot__eye" x="17.3" y="15" width="3.3" height="4.5" rx="1.65" fill="#fff" />
    </svg>
  );
}
