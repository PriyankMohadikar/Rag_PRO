const PATHS = {
  ask: 'M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM8 9.500h8M8 12.500h5',
  documents: 'M8 3h7l4 4v10a1.500 1.500 0 0 1-1.500 1.500h-9.500A1.500 1.500 0 0 1 6.500 17V4.500A1.500 1.500 0 0 1 8 3ZM14.500 3v4.500H19M4 7v12.500A1.500 1.500 0 0 0 5.500 21H15',
  how: 'M5 8a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5ZM19 21a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5ZM7.500 5.500H15a3.250 3.250 0 0 1 0 6.500H9a3.250 3.250 0 0 0 0 6.500h7.500',
  xray: 'M4 8V5.500A1.500 1.500 0 0 1 5.500 4H8M16 4h2.500A1.500 1.500 0 0 1 20 5.500V8M20 16v2.500a1.500 1.500 0 0 1-1.500 1.500H16M8 20H5.500A1.500 1.500 0 0 1 4 18.500V16M3 12h18M9 8.500h6M9 15.500h6',
  upload: 'M12 16V4M7 9l5-5 5 5M4 16v2.500A1.500 1.500 0 0 0 5.500 20h13a1.500 1.500 0 0 0 1.500-1.500V16',
  close: 'M6 6l12 12M18 6 6 18',
  back: 'M14.500 6 8.500 12l6 6',
  next: 'M9.500 6l6 6-6 6',
  play: 'M8 5.500v13l10.500-6.500L8 5.500Z',
  pause: 'M8.500 5.500v13M15.500 5.500v13',
  send: 'M12 19V5M6 11l6-6 6 6',
  trash: 'M5 7h14M10 7V4.500h4V7M7 7l.8 12a1 1 0 0 0 1 1h6.400a1 1 0 0 0 1-1L17 7M10.500 11v5M13.500 11v5',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 3v1.500M12 19.500V21M3 12h1.500M19.500 12H21M5.600 5.600l1.100 1.100M17.300 17.300l1.100 1.100M5.600 18.400l1.100-1.100M17.300 6.700l1.100-1.100',
  moon: 'M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500Z',
  lock: 'M7 11V8a5 5 0 0 1 10 0v3M6 11h12a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1Z',
} as const

export type IconName = keyof typeof PATHS

export function Icon({ name, size = 22 }: { name: IconName; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}
