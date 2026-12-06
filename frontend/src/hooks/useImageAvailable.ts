import { useEffect, useState } from "react"

/** true, gdy obrazek pod adresem src istnieje i dał się wczytać. */
export function useImageAvailable(src: string): boolean {
  const [available, setAvailable] = useState(false)

  useEffect(() => {
    let active = true
    const image = new Image()
    image.onload = () => active && setAvailable(true)
    image.onerror = () => active && setAvailable(false)
    image.src = src
    return () => {
      active = false
    }
  }, [src])

  return available
}
