import { type RefObject, useEffect, useRef, useState } from 'react'

/** Tells when an element first comes into view, so that its animation can start then. */
export function useSeen<T extends Element>(): [RefObject<T | null>, boolean] {
  const element = useRef<T>(null)
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    if (!element.current) return
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return
        setSeen(true)
        observer.disconnect()
      },
      { threshold: 0.3 },
    )
    observer.observe(element.current)
    return () => observer.disconnect()
  }, [])
  return [element, seen]
}
