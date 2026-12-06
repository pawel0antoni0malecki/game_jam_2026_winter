import { expect, test } from "@playwright/test"

// Ekran miasta (Dashboard): kliknięcie w budynek na grafice przenosi na
// jego ekran. Zalogowany administrator (auth.setup.ts).

const BUILDINGS = [
  { name: "Arena", path: "/arena" },
  { name: "Psychiatryk", path: "/psychiatric" },
  { name: "Lecznica", path: "/infirmary" },
  { name: "Karczma", path: "/tavern" },
]

for (const { name, path } of BUILDINGS) {
  test(`Kliknięcie w budynek ${name} przenosi na ${path}`, async ({ page }) => {
    await page.goto("/")
    const building = page.getByTestId(`city-${path.slice(1)}`)
    await expect(building).toBeVisible()

    await building.click()

    await expect(page).toHaveURL(new RegExp(`${path}$`))
  })
}

test("Najechanie na budynek pokazuje jego nazwę", async ({ page }) => {
  await page.goto("/")
  const tavern = page.getByTestId("city-tavern")
  const label = tavern.getByText("Karczma")
  await expect(label).toHaveCSS("opacity", "0")

  await tavern.hover()

  await expect(label).toHaveCSS("opacity", "1")
  await expect(tavern).toHaveAttribute("aria-label", "Karczma")
})

test("Budynki nie nachodzą na siebie", async ({ page }) => {
  await page.goto("/")
  await expect(page.locator('[data-testid^="city-"]')).toHaveCount(4)
  // wszystkie naraz (jeden układ strony, nawet gdy pasek bohaterów się
  // jeszcze wczytuje)
  const boxes = await page.evaluate(
    (paths) =>
      paths.map((path) => {
        const r = document
          .querySelector(`[data-testid="city-${path.slice(1)}"]`)
          ?.getBoundingClientRect()
        if (!r) throw new Error(`brak ${path}`)
        return { x: r.x, y: r.y, width: r.width, height: r.height }
      }),
    BUILDINGS.map((b) => b.path),
  )
  for (let i = 0; i < boxes.length; i++)
    for (let j = i + 1; j < boxes.length; j++) {
      const [a, b] = [boxes[i], boxes[j]]
      const overlap =
        a.x < b.x + b.width - 1 &&
        b.x < a.x + a.width - 1 &&
        a.y < b.y + b.height - 1 &&
        b.y < a.y + a.height - 1
      expect(overlap, `${BUILDINGS[i].name} / ${BUILDINGS[j].name}`).toBe(false)
    }
})

test("Inne ekrany nie mają budynków miasta", async ({ page }) => {
  await page.goto("/tavern")
  await expect(page.locator('[data-testid^="city-"]')).toHaveCount(0)
})
