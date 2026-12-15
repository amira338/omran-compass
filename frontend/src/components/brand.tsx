export function BrandMark({ size = 40 }: { size?: number }) {
  // compass needle pointing at a land parcel; colors follow the theme tokens
  return (
    <span className="brand-mark" aria-hidden="true" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox="0 0 64 64">
        <circle className="lg-ring" cx="32" cy="32" r="27" strokeWidth="1.8" />
        <path className="lg-ring" d="M32 3V9M32 55V61M3 32H9M55 32H61" strokeWidth="1.8" strokeLinecap="round" />
        <path className="lg-parcel" d="M15 42L30 37.5L34.5 49L19.5 53.5Z" strokeWidth="1.6" strokeLinejoin="round" />
        <path className="lg-ring-a" d="M17.5 47.5L32 43.2" strokeWidth=".9" strokeDasharray="1.6 1.6" />
        <path className="lg-p" d="M27 42L36.7 31.7L31.3 28.3Z" />
        <path className="lg-t" d="M41 19L36.7 31.7L31.3 28.3Z" />
        <circle className="lg-hub" cx="34" cy="30" r="2.4" strokeWidth="1.4" />
      </svg>
    </span>
  )
}

export type Theme = 'light' | 'dark'
export const systemTheme = (): Theme => (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')

/** Small sun/moon switch. The choice lives in memory only (nothing about the user is stored). */
export function ThemeToggle({ theme, onChange }: { theme: Theme; onChange: (t: Theme) => void }) {
  return (
    <div className="o-tog" role="group" aria-label="المظهر">
      <button type="button" className={theme === 'light' ? 'on' : ''} aria-pressed={theme === 'light'}
        aria-label="الوضع الفاتح" onClick={() => onChange('light')}>☀</button>
      <button type="button" className={theme === 'dark' ? 'on' : ''} aria-pressed={theme === 'dark'}
        aria-label="الوضع الداكن" onClick={() => onChange('dark')}>☾</button>
    </div>
  )
}

