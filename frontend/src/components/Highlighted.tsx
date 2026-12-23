import type { ReactNode } from 'react'

/** [start, end) character spans */
export type Spans = [number, number][]

/**
 * Text with two layers of colour: the answer sentences (`answer`, a tinted band) and the search words
 * (`marks`, <mark>). Spans may overlap; the text itself is shown exactly as given.
 */
export function Highlighted({ text, answer = [], marks = [], answerClass = 'hl-answer' }: {
  text: string; answer?: Spans; marks?: Spans; answerClass?: string
}) {
  if (!answer.length && !marks.length) return <>{text}</>
  const cuts = new Set<number>([0, text.length])
  for (const [a, b] of [...answer, ...marks]) { cuts.add(Math.max(0, a)); cuts.add(Math.min(text.length, b)) }
  const points = [...cuts].sort((x, y) => x - y)
  const inside = (spans: Spans, a: number, b: number) => spans.some(([s, e]) => s <= a && b <= e)
  const out: ReactNode[] = []
  for (let i = 0; i < points.length - 1; i++) {
    const [a, b] = [points[i], points[i + 1]]
    if (a === b) continue
    const piece = text.slice(a, b)
    const m = inside(marks, a, b)
    const ans = inside(answer, a, b)
    const node = m ? <mark key={`m${a}`}>{piece}</mark> : piece
    out.push(ans ? <span key={`a${a}`} className={answerClass}>{node}</span> : <span key={`t${a}`}>{node}</span>)
  }
  return <>{out}</>
}
