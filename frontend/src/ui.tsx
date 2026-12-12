import { useEffect, useRef } from 'react'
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
