const drawings = {
  brand: <><path d="M3.5 17.5 10 6.5l6.5 11"/><path d="M8 17.5h12.5L14 6.5"/></>,
  github: <path d="M9 19c-4.2 1.3-4.2-2.1-6-2.5M15 22v-3.4c0-1 .1-1.4-.5-2 3.2-.4 6.5-1.6 6.5-7A5.5 5.5 0 0 0 19.5 6a5 5 0 0 0-.1-3.7s-1.2-.4-3.8 1.4a13.2 13.2 0 0 0-7.2 0C5.8 1.9 4.6 2.3 4.6 2.3A5 5 0 0 0 4.5 6 5.5 5.5 0 0 0 3 9.8c0 5.4 3.3 6.6 6.5 7-.6.5-.5 1.1-.5 2V22"/>,
  branch: <><path d="M6 6v12m0-5a7 7 0 0 0 7-7"/><circle cx="6" cy="4.5" r="1.5"/><circle cx="6" cy="19.5" r="1.5"/><circle cx="14.5" cy="4.5" r="1.5"/></>,
  code: <><path d="m8 6-6 6 6 6m8-12 6 6-6 6m-2-15-4 18"/></>,
  file: <><path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-9z"/><path d="M13 3v7h7M8 14h8m-8 4h6"/></>,
  message: <path d="M21 11.5a7.4 7.4 0 0 1-.8 3.4 7.5 7.5 0 0 1-6.7 4.1 7.4 7.4 0 0 1-3.4-.8L5 20l1.8-5.1A7.4 7.4 0 0 1 6 11.5 7.5 7.5 0 0 1 10.1 4a7.4 7.4 0 0 1 3.4-.8h.4a7.5 7.5 0 0 1 7.1 7.1z"/>,
  link: <><path d="M10 13a4 4 0 0 0 6 .4l4-4a4 4 0 0 0-5.7-5.7l-2.3 2.3m2 5a4 4 0 0 0-6-.4l-4 4a4 4 0 0 0 5.7 5.7l2.3-2.3"/></>,
  layers: <><path d="m12 3 9 5-9 5-9-5 9-5zm-9 9 9 5 9-5m-18 4 9 5 9-5"/></>,
  check: <path d="m5 12 4 4L19 6"/>,
  send: <><path d="m22 2-7 20-4-9-9-4 20-7ZM22 2 11 13"/></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></>,
  alert: <><circle cx="12" cy="12" r="9"/><path d="M12 8v4m0 4h.01"/></>,
  refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 7a7 7 0 0 1 11-1l3 4M4 14l3 4a7 7 0 0 0 11-1"/></>,
}

export default function Icon({ name, size = 18, className }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"
      aria-hidden="true">
      {drawings[name]}
    </svg>
  )
}
