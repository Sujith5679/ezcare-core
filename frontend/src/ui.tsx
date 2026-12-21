import { useEffect, useRef, useState, useId } from 'react'
import type { MouseEvent, ReactNode } from 'react'

export type Navigate = (path: string, replace?: boolean) => void

export function Link({ to, go, children, className, current }: {
  to: string; go: Navigate; children: ReactNode; className?: string; current?: boolean
}) {
  function follow(event: MouseEvent<HTMLAnchorElement>) {
    if (event.button || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
    event.preventDefault()
    go(to)
  }
  return <a href={to} onClick={follow} className={className} aria-current={current ? 'page' : undefined}>{children}</a>
}

export function Icon({ shape }: { shape: 'mark' | 'mail' | 'person' | 'lock' | 'grid' | 'chat' }) {
  return <span className={`icon icon-${shape}`} aria-hidden="true" />
}

export function Arrow() {
  return <span aria-hidden="true" className="arrow">→</span>
}

export function WorkflowSection({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return <section className="panel workflow-section">
    <button className="workflow-toggle" type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(v => !v)}><span><strong>{title}</strong><span>{description}</span></span><span aria-hidden="true">{open ? '−' : '+'}</span></button>
    <div id={id} hidden={!open}>{open && children}</div>
  </section>
}

export function Messages({ error, notice }: { error?: string; notice?: string }) {
  return <>{error && <p role="alert" className="message error">{error}</p>}
    {notice && <p role="status" className="message notice">{notice}</p>}</>
}

export function useRequestSignal() {
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])
  return () => {
    current.current?.abort()
    current.current = new AbortController()
    return current.current.signal
  }
}
