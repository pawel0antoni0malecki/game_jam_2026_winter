import { expect, test } from "@playwright/test"

// Ramki budynków na lewym pasku: każda prowadzi na swoją podstronę, a po
// prawej pokazuje się grafika tej podstrony (albo miejsce na nią).
const BUILDINGS = [
  { title: "Lecznica", path: "/infirmary", art: "lecznica.png" },
  { title: "Psychiatryk", path: "/psychiatric", art: "psychiatryk.png" },
  { title: "Kowal", path: "/blacksmith", art: "kowal.png" },
  { title: "Karczma", path: "/tavern", art: "karczma.png" },
  { title: "Arena", path: "/arena", art: "arena.png" },
  { title: "Ekspedycja", path: "/expedition", art: "ekspedycja.png" },
]

test("Pasek ma ramki w kolejności: Dashboard, Items, budynki", async ({
  page,
}) => {
  await page.goto("/")

  // czekamy, aż pasek się wyrenderuje
  await expect
    .poll(() =>
      page
        .locator('[data-slot="sidebar"] a[href]')
        .evaluateAll((els) =>
          els.map((e) => e.getAttribute("href")).slice(0, 8),
        ),
    )
    .toEqual(["/", "/items", ...BUILDINGS.map((b) => b.path)])
})

for (const { title, path, art } of BUILDINGS) {
  test(`${title}: ramka prowadzi na ${path} z grafiką ${art}`, async ({
    page,
  }) => {
    await page.goto("/")

    // przycisk na lewym pasku (budynki w mieście mają te same nazwy)
    await page.locator(`[data-sidebar=menu-button][href="${path}"]`).click()

    await expect(page).toHaveURL(path)
    await expect(page).toHaveTitle(title)
    const link = page.getByRole("link", { name: title })
    await expect(link).toHaveAttribute("data-active", "true")
    // grafika po prawej: obrazek albo podpowiedź, gdzie go wrzucić
    // (duża grafika po prawej ma object-fill; ta sama jest też w ramce)
    await expect(
      page
        .locator(`img.object-fill[src="/assets/art/${art}"]`)
        .or(page.getByText(`frontend/public/assets/art/${art}`)),
    ).toBeVisible()
  })
}
