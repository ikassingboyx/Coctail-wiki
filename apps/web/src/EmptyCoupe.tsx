/** An empty coupe, drawn from assets/svg/templates/glasses/coupe.svg so it matches the drinks. */
export function EmptyCoupe() {
  return (
    <svg className="empty-glass" viewBox="0 0 128 128" width="128" height="128" aria-hidden="true">
      <ellipse cx="64" cy="116" rx="24" ry="4" fill="#EEF7FB" stroke="#6E98AE" strokeWidth="3" />
      <rect x="62" y="67" width="4" height="47" rx="1" fill="#EEF7FB" stroke="#6E98AE" strokeWidth="2.5" />
      <ellipse cx="64" cy="88" rx="4.5" ry="3" fill="#EEF7FB" stroke="#6E98AE" strokeWidth="2" />
      <path d="M20 36 H108 C108 58 90 68 64 68 C38 68 20 58 20 36 Z" fill="#EEF7FB" />
      <path d="M30 42 C32 52 40 59 50 62 L51 59 C43 56 37 50 36 42 Z" fill="#FFFFFF" opacity="0.6" />
      <path
        d="M20 36 H108 C108 58 90 68 64 68 C38 68 20 58 20 36 Z"
        fill="none"
        stroke="#6E98AE"
        strokeWidth="3"
        strokeLinejoin="round"
      />
    </svg>
  )
}
