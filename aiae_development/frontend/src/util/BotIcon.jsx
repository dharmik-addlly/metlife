/**
 * AIAE's mark in the conversation.
 *
 * Heroicons has no robot, and the prototype draws its own — so this is that
 * same drawing, shaped to take the same props as the icons around it.
 */
export default function BotIcon({ className = "h-5 w-5", ...props }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
      {...props}
    >
      <rect x="4" y="8" width="16" height="12" rx="3" />
      <path d="M12 4.5V8M9 13v1.5M15 13v1.5M2 14h2M20 14h2" />
      <circle cx="12" cy="3.5" r="1" />
    </svg>
  );
}