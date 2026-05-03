/** A curve through two known points that also meets a third, unseen one. */
export function Logo() {
  return (
    <svg className="logo" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="10" fill="#1b2350" />
      <path
        d="M5 22C8.5 5 13 5 16.2 16S23 25.5 26.3 10.5"
        fill="none"
        stroke="#8fa6ff"
        strokeWidth="3.2"
        strokeLinecap="round"
      />
      <circle cx="9.6" cy="9.9" r="3.1" fill="#ff7355" />
      <circle cx="18.6" cy="21.6" r="3.1" fill="#ff7355" />
      <circle cx="26" cy="9.6" r="3.7" fill="#ffc933" />
    </svg>
  )
}
