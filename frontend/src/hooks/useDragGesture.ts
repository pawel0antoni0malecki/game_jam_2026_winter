import {
  type PointerEvent as ReactPointerEvent,
  useEffect,
  useRef,
  useState,
} from "react"

// przesunięcie (px), od którego wciśnięcie jest przeciąganiem, a nie kliknięciem
const DRAG_THRESHOLD = 5
// podświetlenie miejsca pod przeciąganym elementem
const DROP_TARGET = "bg-posciel/15"

interface Options {
  /** Miejsce pod punktem ekranu (do podświetlenia) albo null. */
  findTarget: (x: number, y: number) => HTMLElement | null
  /** Upuszczenie w punkcie ekranu (tylko po prawdziwym przeciągnięciu). */
  onDrop: (x: number, y: number) => void
}

/**
 * Gest przeciągania myszą/palcem. Ruch i puszczenie śledzi całe okno (nie
 * sam przeciągany element), więc przeciąganie nie urywa się, gdy element
 * w trakcie się przerysuje albo zniknie. Escape, utrata okna i puszczenie
 * poza oknem anulują przeciąganie bez śladu (bez „ducha”).
 */
export function useDragGesture({ findTarget, onDrop }: Options) {
  const [ghost, setGhost] = useState<{ x: number; y: number } | null>(null)
  // zawsze najnowsze funkcje: zamknięcia z pierwszego renderu byłyby nieaktualne
  const latest = useRef({ findTarget, onDrop })
  latest.current = { findTarget, onDrop }
  const cleanup = useRef<(() => void) | null>(null)

  // odmontowanie w trakcie przeciągania: zdejmij nasłuch okna
  useEffect(() => () => cleanup.current?.(), [])

  const onPointerDown = (e: ReactPointerEvent<HTMLElement>) => {
    if (e.button !== 0 || cleanup.current) return
    const start = { x: e.clientX, y: e.clientY }
    let dragging = false
    let target: HTMLElement | null = null

    const highlight = (next: HTMLElement | null) => {
      if (target === next) return
      target?.classList.remove(DROP_TARGET)
      next?.classList.add(DROP_TARGET)
      target = next
    }
    const end = () => {
      window.removeEventListener("pointermove", move)
      window.removeEventListener("pointerup", up)
      window.removeEventListener("pointercancel", end)
      window.removeEventListener("blur", end)
      window.removeEventListener("keydown", key)
      document.documentElement.removeEventListener("pointerleave", end)
      highlight(null)
      setGhost(null)
      cleanup.current = null
    }
    const move = (ev: PointerEvent) => {
      if (!dragging) {
        const moved = Math.hypot(ev.clientX - start.x, ev.clientY - start.y)
        if (moved < DRAG_THRESHOLD) return
        dragging = true
      }
      setGhost({ x: ev.clientX, y: ev.clientY })
      highlight(latest.current.findTarget(ev.clientX, ev.clientY))
    }
    const up = (ev: PointerEvent) => {
      const dropped = dragging
      end()
      if (dropped) latest.current.onDrop(ev.clientX, ev.clientY)
    }
    const key = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") end()
    }

    window.addEventListener("pointermove", move)
    window.addEventListener("pointerup", up)
    window.addEventListener("pointercancel", end)
    window.addEventListener("blur", end)
    window.addEventListener("keydown", key)
    // kursor wyszedł poza okno: przeciąganie anulowane
    document.documentElement.addEventListener("pointerleave", end)
    cleanup.current = end
  }

  return { ghost, handlers: { onPointerDown } }
}

/** Pierwszy element pasujący do selektora w punkcie ekranu (przez wszystkie
 * warstwy: znikający dymek może jeszcze leżeć nad miejscem). */
export function elementAt(
  x: number,
  y: number,
  selector: string,
): HTMLElement | null {
  for (const el of document.elementsFromPoint(x, y)) {
    const found = el.closest<HTMLElement>(selector)
    if (found) return found
  }
  return null
}
