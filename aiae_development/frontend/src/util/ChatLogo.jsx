export default function ChatLogo({ className = "h-5 w-5" }) {
  return (
    <span aria-hidden="true" className={`inline-flex shrink-0 overflow-hidden ${className}`}>
      <img
        src={`${import.meta.env.BASE_URL}conversation-logo-option-2.png`}
        alt=""
        draggable={false}
        className="h-full w-full object-contain"
      />
    </span>
  );
}
