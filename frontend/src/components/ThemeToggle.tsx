import { useState } from 'react'
import { Icon } from './Icon'

export function ThemeToggle({ className = 'icon-button' }: { className?: string }) {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  const next = theme === 'dark' ? 'light' : 'dark'
  return (
    <button
      type="button" className={className} aria-label={`Switch to ${next} colours`} title={`Switch to ${next} colours`}
      onClick={() => {
        document.documentElement.dataset.theme = next
        localStorage.setItem('folio-theme', next)
        document.querySelector<HTMLMetaElement>('meta[name=theme-color]')!.content = next === 'dark' ? '#071f1b' : '#0f3d36'
        setTheme(next)
      }}
    >
      <Icon name={next === 'dark' ? 'moon' : 'sun'} />
    </button>
  )
}
