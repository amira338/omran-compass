import type { CheckStatus } from '../../api/check'

/** Each state has its own icon and words, not colour alone. */
export const STATUS: Record<CheckStatus, { label: string; icon: string; cls: string }> = {
  compliant: { label: 'متوافق', icon: '✓', cls: 'ok' },
  conflict: { label: 'مخالف', icon: '✕', cls: 'bad' },
  uncertain: { label: 'يحتاج تفسير', icon: '؟', cls: 'warn' },
}

export function StatusChip({ status, compact }: { status: CheckStatus | null; compact?: boolean }) {
  if (!status) return <span className="status plain">لم يُفحص</span>
  const s = STATUS[status]
  return (
    <span className={`status ${s.cls} ${compact ? 'compact' : ''}`}>
      <span className="status-icon" aria-hidden="true">{s.icon}</span>{s.label}
    </span>
  )
}
