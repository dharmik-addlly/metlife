export default function ChatLogo({ className = "h-5 w-5" }) {
  return (
    <span aria-hidden="true" className={`inline-flex shrink-0 overflow-hidden ${className}`}>
      <img
        src={`${import.meta.env.BASE_URL}MetLife-Inspired%20Chat%20Logo.png`}
        alt=""
        draggable={false}
        className="h-full w-full scale-[1.8] object-cover"
      />
    </span>
  );
}
