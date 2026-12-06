import type { ReactNode } from "react"

// Wspólny wygląd ekranów logowania i rejestracji w palecie gry:
// ciemna piwnica, popielata ramka, "ostrzeżenie" (interakcja) przy fokusie,
// "świeża rana" przy błędzie.
export const fieldClass =
  "h-11 rounded-sm border-popiol bg-piwnica/80 px-3 text-lg text-posciel md:text-lg " +
  "placeholder:text-szum/60 selection:bg-siniak selection:text-posciel " +
  "focus-visible:border-ostrzezenie focus-visible:ring-ostrzezenie/30 " +
  "aria-invalid:border-rana aria-invalid:ring-rana/30 dark:bg-piwnica/80"
export const labelClass =
  "text-lg tracking-wide text-jarzeniowka data-[error=true]:text-jarzeniowka"
export const messageClass =
  "border-l-2 border-rana pl-2 text-sm text-posciel/90"
export const submitClass =
  "mt-3 h-11 w-full rounded-sm bg-ostrzezenie text-xl tracking-wider text-pustka hover:bg-swieca focus-visible:ring-swieca/40"
// Półprzezroczysta ramka w palecie gry (logowanie, rejestracja, ustawienia).
export const panelClass =
  "rounded-sm border border-popiol/70 bg-sadza/55 shadow-[0_0_80px_rgba(11,11,13,0.9)] backdrop-blur-sm"
export const footerLinkClass =
  "text-ostrzezenie underline-offset-4 hover:text-swieca hover:underline"

// Obraz tła ekranów logowania i rejestracji. Plik wrzuć do
// frontend/public/assets/backgrounds/ (najlepiej JPG lub WebP, ok. 1920x1080).
// Brak pliku nie psuje strony: zostaje samo ciemne tło z gradientami.
const AUTH_BACKGROUND = "/assets/backgrounds/logowanie.jpg"

interface GameAuthLayoutProps {
  title: string
  footer: ReactNode
  children: ReactNode
}

export function GameAuthLayout({
  title,
  footer,
  children,
}: GameAuthLayoutProps) {
  return (
    <main className="relative flex min-h-svh items-center justify-center overflow-hidden bg-pustka p-6 font-gothic">
      {/* Obraz tła, lekko przyciemniony, żeby panel był czytelny. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-cover bg-center opacity-60"
        style={{ backgroundImage: `url(${AUTH_BACKGROUND})` }}
      />
      {/* Tło: zimne światło jarzeniówki z góry, mgła "siniaka" i winieta. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(201,209,192,0.10),transparent_55%)]"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_15%_85%,rgba(61,43,71,0.40),transparent_45%)]"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_35%,#0b0b0d_100%)]"
      />

      {/* Panel: stojący prostokąt (co najmniej 2:3), półprzezroczysty, na środku. */}
      <section
        className={`relative z-10 flex aspect-[2/3] w-full max-w-[22rem] flex-col px-8 py-10 ${panelClass}`}
      >
        <h1 className="text-center text-4xl tracking-wider text-posciel">
          {title}
        </h1>
        {children}
        <p className="text-center text-sm text-szum">{footer}</p>
      </section>
    </main>
  )
}
