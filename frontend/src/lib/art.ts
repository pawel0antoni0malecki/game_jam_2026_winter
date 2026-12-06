// Ścieżki grafik gry (pliki w frontend/public/assets/art/). Każda grafika
// jest używana dwa razy: w ramce przycisku na lewym pasku i jako duża
// grafika po prawej stronie ekranu na swojej podstronie.
export const DASHBOARD_ART = "/assets/art/prawa-grafika.png"
export const INVENTORY_ART = "/assets/art/ekwipunek.png"
export const INFIRMARY_ART = "/assets/art/lecznica.png"
export const PSYCHIATRIC_ART = "/assets/art/psychiatryk.png"
export const BLACKSMITH_ART = "/assets/art/kowal.png"
export const TAVERN_ART = "/assets/art/karczma.png"
export const ARENA_ART = "/assets/art/arena.png"
export const EXPEDITION_ART = "/assets/art/ekspedycja.png"

/** Duża grafika po prawej stronie dla danej podstrony (domyślnie Dashboard). */
export const PAGE_ART: Record<string, string> = {
  "/items": INVENTORY_ART,
  "/infirmary": INFIRMARY_ART,
  "/psychiatric": PSYCHIATRIC_ART,
  "/blacksmith": BLACKSMITH_ART,
  "/tavern": TAVERN_ART,
  "/arena": ARENA_ART,
  "/expedition": EXPEDITION_ART,
}

export function pageArt(pathname: string): string {
  return PAGE_ART[pathname] ?? DASHBOARD_ART
}

/** Prostokąt w procentach rozmiaru grafiki: [lewo, góra, prawo, dół]. */
export type ArtRect = [number, number, number, number]

// Położenie przegródek na grafice ekwipunek.png (1344 x 896), zmierzone
// z jasności pikseli: ciemne wnętrza między jaśniejszymi listwami.
// Kolumny i rzędy jako [początek, koniec] w procentach szerokości/wysokości.
// liczba kolumn przegródek na półce (pole ekwipunku (x, y) = kolumna x, rząd y)
export const INVENTORY_SHELF_COLUMNS = 6

const INVENTORY_COLUMNS: [number, number][] = [
  [5.9, 18.45],
  [20.24, 33.41],
  [35.27, 48.51],
  [50.22, 63.54],
  [65.25, 78.57],
  [80.43, 93.75],
]
const INVENTORY_ROWS: [number, number][] = [
  [9.3, 28.12],
  [30.92, 48.66],
  [51.34, 69.2],
  [72.21, 91.07],
]

/** Przegródki ekwipunku wierszami: [rząd][kolumna]. */
export const INVENTORY_DRAWERS: ArtRect[][] = INVENTORY_ROWS.map(
  ([top, bottom]) =>
    INVENTORY_COLUMNS.map(
      ([left, right]): ArtRect => [left, top, right, bottom],
    ),
)

// Miejsca na postacie na łóżkach w lecznica.png (1344 x 896), od lewej.
// Pod każdym miejscem jest jeszcze napis z ceną leczenia.
export const INFIRMARY_BEDS: ArtRect[] = [
  [10.4, 33, 27.4, 63],
  [41.3, 33, 58.3, 63],
  [71.8, 33, 88.8, 63],
]

// Miejsca na postacie na drzwiach cel w psychiatryk.png (1344 x 896), od
// lewej (cele 1, 2, 3). Pod każdym miejscem: cena leczenia psychiki.
export const PSYCHIATRIC_CELLS: ArtRect[] = [
  [11.7, 28, 28.7, 58],
  [40.9, 28, 57.9, 58],
  [70.4, 28, 87.4, 58],
]

// 4 pola na bohaterów na piasku w arena.png (1344 x 896), od lewej; pod
// nimi napis „Walcz”. Kwadratowe przy grafice nad paskiem bohaterów.
export const ARENA_SLOTS: ArtRect[] = [
  [25, 52, 36, 68.5],
  [38, 52, 49, 68.5],
  [51, 52, 62, 68.5],
  [64, 52, 75, 68.5],
]

// Kuźnia, kowal.png (1344 x 896): z lewej ramka ulepszania broni (nad
// stojakiem z bronią), w środku pole na bohatera (nad kowadłem), z prawej
// ramka ulepszania pancerza (przy zbroi). Kolejność: broń, pole, pancerz.
export const FORGE_PLACES: ArtRect[] = [
  [3, 12, 30, 82],
  [44.5, 48, 55.5, 64.5],
  [70, 12, 97, 82],
]

// Budynki na grafice miasta prawa-grafika.png (Dashboard): kliknięcie
// przenosi na ekran budynku. Kolejność jak w CITY_BUILDINGS.
export const CITY_BUILDINGS: { name: string; to: string; rect: ArtRect }[] = [
  { name: "Arena", to: "/arena", rect: [0, 0, 15, 21] },
  // zamek z kratą na wzgórzu: psychiatryk
  { name: "Psychiatryk", to: "/psychiatric", rect: [15, 5, 60, 51] },
  { name: "Lecznica", to: "/infirmary", rect: [9, 51, 36, 88] },
  { name: "Karczma", to: "/tavern", rect: [52, 52, 97, 88] },
]

/** Miejsca podświetlane po najechaniu myszką, osobno dla każdej podstrony. */
export const PAGE_HOTSPOTS: Record<string, ArtRect[]> = {
  "/items": INVENTORY_DRAWERS.flat(),
  "/infirmary": INFIRMARY_BEDS,
  "/psychiatric": PSYCHIATRIC_CELLS,
  "/arena": ARENA_SLOTS,
  // wyprawa: te same 4 pola co arena (ta sama drużyna wyprawy)
  "/expedition": ARENA_SLOTS,
  "/blacksmith": FORGE_PLACES,
  "/": CITY_BUILDINGS.map((b) => b.rect),
}

// --- artefakty ------------------------------------------------------------------
// Grafiki artefaktów: frontend/public/assets/artifacts/<id>.png, gdzie <id> to
// numer artefaktu z bazy (tabela artifact_definition). Lista poniżej:
//    1 Amulet Strażnika Krypt      7 Kamień Szybkości
//    2 Pierścień Cienia            8 Księga Zakazanych Szeptów
//    3 Krwawy Kieł                 9 Zwierciadło Mściciela
//    4 Lampa Spokojnego Światła   10 Talizman Szczęścia
//    5 Różaniec Cierpliwych       11 Zegar Wiedzy
//    6 Żelazne Serce              12 Amulet Ostatniej Szansy
export const ARTIFACTS_DIR = "/assets/artifacts"

/** Ścieżka grafiki artefaktu o danym id (definition_id z API). */
export function artifactImage(definitionId: number): string {
  return `${ARTIFACTS_DIR}/${definitionId}.png`
}
