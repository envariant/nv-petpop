// One Playwright test per customer-app screen and behaviour (BRIEF Sections 2, 4, 16 and 17), on a
// kiosk and on a phone, a tablet and a desktop in app mode.
import { expect, test, type Page } from '@playwright/test';
import { checkout, devCode, enter, expectEntered, kiosk, resultUrl, toDesign, typeOnKeyboard } from './helpers';

test('1 attract loop shows a figurine, caption and starts a session on touch', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText(kiosk() ? 'Tap to make yours' : 'Make yours')).toBeVisible();
  await expect(page.getByTestId('attract-caption')).toHaveText('Biscuit the Corgi');
  await expect(page.locator('[data-screen=attract] canvas')).toBeVisible();
  await page.getByTestId('attract').tap();
  await expect(page.locator('[data-screen=species]')).toBeVisible();
});

test('2 species tiles set the species accent', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-cat').tap();
  await expect(page.locator('.kiosk')).toHaveAttribute('data-species', 'cat');
  await expect(page.getByTestId('breed-siamese')).toBeVisible();
});

test('3 breed search (on-screen keyboard on a kiosk) and the Mixed tile', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-dog').tap();
  await expect(page.getByTestId('breed-mixed')).toBeAttached();
  // a breed with a kit in the release shows its thumbnail; one without keeps the silhouette
  const thumb = page.getByTestId('breed-thumb-shiba_inu');
  await thumb.scrollIntoViewIfNeeded();
  await expect(thumb).toBeVisible();
  await expect.poll(() => thumb.evaluate((img: HTMLImageElement) => (img.complete ? img.naturalWidth : 0))).toBeGreaterThan(0);
  await expect(page.getByTestId('breed-thumb-corgi_pembroke')).toHaveCount(0);
  if (kiosk()) {
    await page.getByTestId('breed-search').tap();
    await typeOnKeyboard(page, 'cor');
  } else await page.getByTestId('breed-search-input').fill('cor');
  await expect(page.getByTestId('breed-corgi_pembroke')).toBeVisible();
  await expect(page.getByTestId('breed-shiba_inu')).toHaveCount(0);
  await page.getByTestId('breed-corgi_pembroke').tap();
  await expect(page.getByText('Design your Pembroke Welsh Corgi')).toBeVisible();
});

test('3b every breed tile is the same: its picture and its name in the same place, the name in at most two lines', async ({ page }) => {
  // A tile's picture box and its name box sit at fixed offsets, and every breed's short name fits two
  // lines of the narrowest tile each layout has, so the clamp never cuts one
  for (const species of ['dog', 'cat']) {
    await page.goto('/');
    await page.getByTestId('attract').tap();
    await page.getByTestId(`species-${species}`).tap();
    await expect(page.getByTestId('breed-mixed')).toBeAttached();
    const tiles = await page.getByTestId('breed-grid').evaluate((grid) => [...grid.querySelectorAll('button')].map((b) => {
      const name = b.querySelector<HTMLElement>('[data-testid$="-name"]')!;
      const pic = b.firstElementChild as HTMLElement;
      const box = b.getBoundingClientRect();
      const line = parseFloat(getComputedStyle(name).lineHeight);
      return { id: b.dataset.testid, height: Math.round(box.height), pic: Math.round(pic.getBoundingClientRect().top - box.top),
        name: Math.round(name.getBoundingClientRect().top - box.top), lines: Math.round(name.scrollHeight / line), label: name.textContent,
        // the name's box holds two whole lines, and the tile holds the whole box
        fits: name.clientHeight >= 2 * line - 1 && name.getBoundingClientRect().bottom <= box.bottom - 4 };
    }));
    expect(tiles.length).toBeGreaterThan(20);
    const long = tiles.filter((t) => t.lines > 2).map((t) => `${t.label} (${t.lines} lines)`);
    expect(long, `${species}: short names over two lines`).toEqual([]);
    expect(tiles.filter((t) => !t.fits).map((t) => t.label), `${species}: a name box cut short`).toEqual([]);
    for (const k of ['height', 'pic', 'name'] as const) expect(new Set(tiles.map((t) => t[k])).size, `${species}: one ${k} for every tile`).toBe(1);
  }
});

test('4 design: the library assembler swaps parts live on the kiosk GPU', async ({ page }) => {
  await toDesign(page, 'cat', 'siamese');
  await expect(page.getByText('Design your Siamese')).toBeVisible();
  await expect(page.getByTestId('design-preview').locator('canvas')).toBeVisible();
  await expect(page.getByTestId('part-tiles').locator('button').first()).toBeVisible();
  await page.getByTestId('region-ears').tap();
  const tiles = page.getByTestId('part-tiles').locator('button');
  const other = page.getByTestId((await tiles.and(page.locator('[aria-pressed=false]')).first().getAttribute('data-testid'))!);
  await other.tap();
  await expect(other).toHaveAttribute('aria-pressed', 'true');
  await expect(tiles.and(page.locator('[aria-pressed=true]'))).toHaveCount(1);
  await page.getByTestId('region-family').tap();
  await expect(page.getByTestId('part-tiles').locator('[aria-pressed=true]')).toHaveCount(1);
  // Breeds built on the same mesh are labelled so; the proxy library has one mesh per species.
  await expect(page.getByTestId('shared-mesh')).toContainText('shape');
});

test('4b design: a breed with a part kit is a figure of parts: shape, markings, paint, extras, ordered and printed', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-dog').tap();
  if (kiosk()) {
    await page.getByTestId('breed-search').tap();
    await typeOnKeyboard(page, 'labrador');
  } else await page.getByTestId('breed-search-input').fill('labrador');
  await page.getByTestId('breed-labrador').tap();
  await expect(page.getByText('Design your Labrador Retriever')).toBeVisible();
  // a figure of parts: the parts placed and painted, every tab offered
  await expect(page.getByTestId('tab-paint')).toBeVisible();
  const view = page.getByTestId('design-preview');
  await expect(view).toHaveAttribute('data-ready', 'true', { timeout: 30_000 });
  await expect(view.locator('canvas')).toBeVisible();
  const before = await view.getAttribute('data-shape');
  // a torso shape (preset) and another tail re-place the parts
  await page.getByTestId('kit-body-default-stocky').tap();
  await expect(page.getByTestId('kit-body-default-stocky')).toHaveAttribute('aria-pressed', 'true');
  await expect(view).not.toHaveAttribute('data-shape', before!);
  await page.getByTestId('kit-tail-plume').tap();
  await expect(page.getByTestId('kit-tail-plume')).toHaveAttribute('aria-pressed', 'true');
  // markings: socks on, a coat colour, the nose (the head has a nose mask)
  await page.getByTestId('tab-patterns').tap();
  await expect(page.getByTestId('kit-marking-white_chest')).toHaveAttribute('aria-pressed', 'true'); // the breed's default texture
  await page.getByTestId('kit-marking-white_socks').tap();
  await expect(page.getByTestId('kit-marking-white_socks')).toHaveAttribute('aria-pressed', 'true');
  await page.locator('[data-testid^="kit-coat-"]').nth(2).tap();
  await expect(page.getByTestId('kit-nose')).toBeVisible();
  // spots on the part they land on (mirrored), undone and painted again; a collar on its socket
  await page.getByTestId('tab-paint').tap();
  await page.getByTestId('tool-spot-l').tap();
  const canvas = view.locator('canvas');
  const box = (await canvas.boundingBox())!;
  await canvas.tap({ position: { x: box.width * 0.5, y: box.height * 0.5 } });
  await expect(page.getByTestId('stamp-count')).toContainText(/^[12]\//);
  await page.getByTestId('undo').tap();
  await expect(page.getByTestId('stamp-count')).toContainText(/^0\//);
  await canvas.tap({ position: { x: box.width * 0.5, y: box.height * 0.5 } });
  await expect(page.getByTestId('stamp-count')).toContainText(/^[12]\//);
  await page.getByTestId('tab-extras').tap();
  await page.getByTestId('shell-shell_collar').tap();
  await expect(page.getByTestId('shell-shell_collar')).toHaveAttribute('aria-pressed', 'true');
  await expect(view).toHaveAttribute('data-extras', 'shell_collar');
  await page.getByTestId('design-price').tap();
  await expect(page.getByTestId('design-quote')).toContainText('Collar');
  await expect(page.getByTestId('design-quote')).toContainText('Hand-painted');
  await page.waitForTimeout(600);
  await page.screenshot({ path: `test-results/kit-design-${test.info().project.name}.png` });
  // ordered like any figurine: named, a contact, paid, printed
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Goldie');
  await page.getByTestId('key-done').tap();
  await checkout(page, 'goldie@example.com');
  await page.getByTestId('pay-paynow').tap();
  await page.getByTestId('pay-simulate').tap();
  await expect(page.getByTestId('order-ticket')).toContainText('PP-');
  await expect(page.getByTestId('order-qr')).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText('Goldie is on the way!')).toBeVisible();
});

test('4c design: a head-only kit is a bust: its colours alone (coat, markings, eyes, nose) and an artwork drawn at its size, priced as a bust, ordered', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-dog').tap();
  if (kiosk()) {
    await page.getByTestId('breed-search').tap();
    await typeOnKeyboard(page, 'shiba');
  } else await page.getByTestId('breed-search-input').fill('shiba');
  await page.getByTestId('breed-shiba_inu').tap();
  const view = page.getByTestId('design-preview');
  await expect(view).toHaveAttribute('data-ready', 'true', { timeout: 30_000 });
  // One Colours tab, no shape, paint or extras
  await expect(page.getByRole('tab')).toHaveCount(1);
  await expect(page.getByTestId('tab-patterns')).toHaveText('Colours');
  for (const t of ['shape', 'paint', 'extras']) await expect(page.getByTestId(`tab-${t}`)).toHaveCount(0);
  // the head's regions: coat, markings and a third colour, eyes, nose; the markings are always on
  for (const id of ['kit-coat', 'kit-secondary', 'kit-tertiary', 'kit-eyes', 'kit-nose']) await expect(page.getByTestId(id).first()).toBeVisible();
  // its own coat: a layer in its own colour and a switch for the ears it colours, both on, each sized
  await expect(page.getByTestId('kit-marking-coat_b')).toHaveText('Coat 2');
  await expect(page.getByTestId('kit-marking-coat_b')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('kit-marking-own_ears')).toHaveText("Breed's ears");
  await expect(page.getByTestId('kit-size-coat_b')).toHaveValue('0.5');
  await expect(page.locator('[data-testid^="kit-colour-coat_b-"]').first()).toBeVisible();
  await expect(page.locator('[data-testid^="kit-colour-own_ears-"]')).toHaveCount(0); // a switch has no colour: its layer's
  await page.getByTestId('kit-size-own_ears').fill('0.9');
  await page.getByTestId('kit-marking-own_ears').tap();
  await expect(page.getByTestId('kit-marking-own_ears')).toHaveAttribute('aria-pressed', 'false');
  await expect(page.getByTestId('kit-size-own_ears')).toHaveCount(0);
  await expect(view).toHaveAttribute('data-ready', 'true');
  // its artwork: brows, off by default; on, it has its own colour and a size, drawn here as it prints
  await expect(page.locator('[data-testid^="kit-marking-"]')).toHaveCount(3);
  await expect(page.getByTestId('kit-size-brows')).toHaveCount(0);
  await page.getByTestId('kit-marking-brows').tap();
  await expect(page.getByTestId('kit-marking-brows')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('kit-size-brows')).toHaveValue('0.45'); // the artwork's default size
  await page.getByTestId('kit-size-brows').fill('0.8');
  await expect(page.getByTestId('kit-size-brows')).toHaveValue('0.8');
  await page.locator('[data-testid^="kit-colour-brows-"]').nth(3).tap();
  await expect(view).toHaveAttribute('data-ready', 'true');
  await page.locator('[data-testid^="kit-coat-"]').nth(2).tap();
  await page.locator('[data-testid^="kit-secondary-"]').nth(4).tap();
  await page.locator('[data-testid^="kit-eyes-"]').nth(1).tap();
  await expect(page.locator('[data-testid^="kit-coat-"]').nth(2)).toHaveAttribute('aria-pressed', 'true');
  await page.getByTestId('design-price').tap();
  await expect(page.getByTestId('design-quote')).toContainText('Bust');
  await expect(page.getByTestId('design-quote')).not.toContainText('Pose');
  await page.waitForTimeout(600);
  await page.screenshot({ path: `test-results/bust-design-${test.info().project.name}.png` });
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Snoopy');
  await page.getByTestId('key-done').tap();
  await checkout(page, 'snoopy@example.com');
  await page.getByTestId('pay-paynow').tap();
  await page.getByTestId('pay-simulate').tap();
  await expect(page.getByTestId('order-ticket')).toContainText('PP-');
  await expect(page.getByTestId('order-qr')).toBeVisible({ timeout: 90_000 });
});

test('3c breed list: Mixed first, a letter jump, and Mixed offered when a search finds nothing', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-dog').tap();
  const tiles = page.getByTestId('breed-grid').locator('button');
  await expect(tiles.first()).toHaveAttribute('data-testid', 'breed-mixed');
  await expect(page.getByTestId('scroll-more')).toBeVisible(); // the list says that it goes on
  const jumps = page.getByTestId('breed-jumps').locator('button');
  await expect(jumps).toHaveCount(5);
  const letter = (await jumps.last().textContent())![0];
  await jumps.last().tap();
  await expect(page.getByTestId('breed-grid').locator('[data-testid$="-name"]').filter({ hasText: new RegExp(`^${letter}`) }).first()).toBeInViewport();
  await expect(tiles.first()).not.toBeInViewport();
  if (kiosk()) {
    await page.getByTestId('breed-search').tap();
    await typeOnKeyboard(page, 'zzz');
  } else await page.getByTestId('breed-search-input').fill('zzz');
  await expect(page.getByText('No breed matches “zzz”')).toBeVisible();
  await expect(tiles).toHaveCount(1);
  await page.getByTestId('breed-mixed').tap();
  await expect(page.locator('[data-screen=design]')).toBeVisible();
});

test('back: one step at a time with the design kept; starting over asks first', async ({ page }) => {
  await toDesign(page);
  await page.getByTestId('tab-patterns').tap();
  await page.getByTestId('base-cream').tap();
  await page.getByTestId('back').tap();
  await expect(page.locator('[data-screen=breed]')).toContainText('is kept until you pick another breed');
  await page.getByTestId('breed-corgi_pembroke').tap();
  await page.getByTestId('tab-patterns').tap();
  await expect(page.getByTestId('base-cream')).toHaveAttribute('aria-pressed', 'true'); // the design as it was
  await page.getByTestId('home').tap();
  await page.getByTestId('ask-no').tap();
  await expect(page.getByTestId('base-cream')).toHaveAttribute('aria-pressed', 'true');
  await page.getByTestId('home').tap();
  await page.getByTestId('ask-yes').tap();
  await expect(page.locator('[data-screen=attract]')).toBeVisible();
  // with nothing designed there is nothing to ask
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-dog').tap();
  await page.getByTestId('home').tap();
  await expect(page.locator('[data-screen=attract]')).toBeVisible();
});

test("back: the browser's Back goes one screen back and leaves only from the start", async ({ page }) => {
  test.skip(kiosk(), 'a kiosk has no browser Back');
  await page.goto('/paid'); // the page before
  await toDesign(page);
  await page.getByTestId('to-name').tap();
  await expect(page.locator('[data-screen=name]')).toBeVisible();
  for (const screen of ['design', 'breed', 'species']) {
    await page.goBack();
    await expect(page.locator(`[data-screen=${screen}]`)).toBeVisible();
  }
  await page.goBack(); // a design is under way: it asks, and Back again closes the question
  await expect(page.getByTestId('ask')).toBeVisible();
  await page.goBack();
  await expect(page.getByTestId('ask')).toHaveCount(0);
  await expect(page.locator('[data-screen=species]')).toBeVisible();
  await page.getByTestId('home').tap();
  await page.getByTestId('ask-yes').tap();
  await expect(page.locator('[data-screen=attract]')).toBeVisible();
  await page.waitForTimeout(300); // the steps' own entries are dropped
  await page.goBack();
  await expect(page.getByTestId('paid-page')).toBeVisible();
});

test('design: back to the breed look keeps the name; the figure turns while painting', async ({ page }) => {
  await toDesign(page);
  await expect(page.getByTestId('design-price')).toBeVisible();
  await expect(page.getByTestId('reset-look')).toHaveCount(0); // nothing changed yet
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Rex');
  await page.getByTestId('name-back').tap();
  await expect(page.getByTestId('reset-look')).toHaveCount(0);
  await page.getByTestId('tab-paint').tap();
  const canvas = page.getByTestId('design-preview').locator('canvas');
  const box = (await canvas.boundingBox())!;
  const at = { x: box.width * 0.45, y: box.height * 0.6 };
  await canvas.tap({ position: at });
  await expect(page.getByTestId('stamp-count')).toContainText(/^[12]\//);
  const front = await canvas.screenshot();
  await page.getByTestId('turn-right').tap();
  await page.getByTestId('turn-right').tap();
  await expect.poll(async () => (await canvas.screenshot()).equals(front)).toBe(false);
  await expect(page.getByTestId('stamp-count')).toContainText(/^[12]\//); // turning paints nothing
  await page.waitForTimeout(1500);
  await canvas.tap({ position: at });
  await expect(page.getByTestId('stamp-count')).toContainText(/^[2-4]\//); // and its back can be painted
  await page.screenshot({ path: `test-results/paint-back-${test.info().project.name}.png` });
  await page.getByTestId('reset-look').tap();
  await page.getByTestId('ask-yes').tap();
  await expect(page.getByTestId('stamp-count')).toContainText(/^0\//);
  await expect(page.getByTestId('reset-look')).toHaveCount(0);
  await page.getByTestId('to-name').tap();
  await expectEntered(page, 'pet-name', 'Rex');
});

test('checkout: an empty name or contact says so, and the order is summed up before it is placed', async ({ page }) => {
  await toDesign(page);
  const price = (await page.getByTestId('design-price').textContent())!;
  // every way on is on the screen, with "Make it unique" beside it
  await expect(page.getByTestId('make-unique')).toBeVisible();
  const next = (await page.getByTestId('to-name').boundingBox())!;
  expect(next.x).toBeGreaterThanOrEqual(0);
  expect(next.x + next.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.getByTestId('to-name').tap();
  await page.getByTestId('key-done').tap();
  await expect(page.getByTestId('name-missing')).toBeVisible();
  await enter(page, 'pet-name', 'Rex');
  await expect(page.getByTestId('name-missing')).toHaveCount(0);
  await page.getByTestId('key-done').tap();
  await expect(page.getByTestId('order-summary')).toContainText('Rex');
  await expect(page.getByTestId('order-summary')).toContainText('Corgi');
  await expect(page.getByTestId('summary-total')).toHaveText(price);
  await expect(page.getByTestId('contact-place')).toHaveText(`Place my order · ${price}`);
  await page.getByTestId('contact-place').tap();
  await expect(page.getByTestId('contact-missing')).toContainText('email');
  await page.waitForTimeout(500);
  await page.screenshot({ path: `test-results/checkout-${test.info().project.name}.png` });
  await expect(page.locator('[data-screen=contact]')).toBeVisible();
});

test('contrast: words on the main buttons are at least 4.5:1, for dogs and cats', async ({ page }) => {
  for (const sp of ['dog', 'cat'] as const) {
    await toDesign(page, sp, sp === 'dog' ? 'corgi_pembroke' : 'siamese');
    const ratio = await page.getByTestId('to-name').evaluate((b) => {
      const lum = (c: string) => {
        const [r, g, bl] = c.match(/[\d.]+/g)!.slice(0, 3).map((x) => Number(x) / 255).map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
      };
      const [x, y] = [lum(getComputedStyle(b).color), lum(getComputedStyle(b).backgroundColor)];
      return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
    });
    expect(ratio, sp).toBeGreaterThanOrEqual(4.5);
  }
});

test('layout: the design preview and its tools share the screen without scrolling the page', async ({ page }) => {
  await toDesign(page);
  const preview = (await page.getByTestId('design-preview').boundingBox())!;
  const tabs = (await page.getByTestId('tab-shape').boundingBox())!;
  const view = page.viewportSize()!;
  expect(preview.width * preview.height).toBeGreaterThan(0.18 * view.width * view.height); // a large preview
  expect(tabs.y + tabs.height).toBeLessThanOrEqual(view.height); // tools on screen
  if (view.width > view.height && view.width >= 768) expect(tabs.x).toBeGreaterThan(preview.x + preview.width * 0.9); // side by side
  else expect(tabs.y).toBeGreaterThan(preview.y); // stacked
  expect(await page.evaluate(() => document.scrollingElement!.scrollHeight <= window.innerHeight + 1)).toBe(true);
});

test('design tools: pattern layers with a coverage slider and a colour per layer', async ({ page }) => {
  await toDesign(page);
  await page.getByTestId('tab-patterns').tap();
  const layer = page.getByTestId('pattern-tiles').locator('[aria-pressed=false]').first();
  const id = (await layer.getAttribute('data-testid'))!.replace('pattern-', '');
  await layer.tap();
  await expect(page.getByTestId(`layer-${id}`)).toBeVisible();
  await page.getByTestId(`coverage-${id}`).fill('0.8');
  await expect(page.getByTestId(`coverage-${id}`)).toHaveValue(/0\.8/);
  await page.getByTestId(`layer-colour-${id}-black`).tap();
  await expect(page.getByTestId(`layer-colour-${id}-black`)).toHaveAttribute('aria-pressed', 'true');
  await page.getByTestId('base-cream').tap();
  await expect(page.getByTestId('base-cream')).toHaveAttribute('aria-pressed', 'true');
});

test('design tools: tap-to-stamp with symmetry, brush and undo', async ({ page }) => {
  await toDesign(page);
  await page.getByTestId('tab-paint').tap();
  await page.getByTestId('tool-spot-l').tap();
  const box = (await page.getByTestId('design-preview').boundingBox())!;
  await page.getByTestId('design-preview').locator('canvas').tap({ position: { x: box.width * 0.42, y: box.height * 0.6 } });
  await expect(page.getByTestId('stamp-count')).toContainText(/^[12]\//);
  await page.getByTestId('undo').tap();
  await expect(page.getByTestId('stamp-count')).toContainText(/^0\//);
  await page.getByTestId('symmetry').tap();
  await expect(page.getByTestId('symmetry')).toHaveAttribute('aria-pressed', 'false');
  await page.getByTestId('tool-brush').tap();
  await page.getByTestId('design-preview').locator('canvas').tap({ position: { x: box.width * 0.42, y: box.height * 0.6 } });
  await expect(page.getByTestId('stamp-count')).toContainText(/^1\//);
});

test('design tools: accessories on sockets, eye and nose colours', async ({ page }) => {
  await toDesign(page);
  // the live price: extras are priced lines of their own
  await expect(page.getByTestId('design-price')).toHaveText(/S\$\d+\.\d\d/);
  const start = Number((await page.getByTestId('design-price').textContent())!.replace('S$', ''));
  await page.getByTestId('tab-extras').tap();
  await page.getByTestId('shell-shell_bandana').tap();
  await expect(page.getByTestId('shell-shell_bandana')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('design-price')).toHaveText(`S$${(start + 5).toFixed(2)}`);
  await page.getByTestId('shell-shell_collar').tap(); // same socket: replaces the bandana
  await expect(page.getByTestId('shell-shell_bandana')).toHaveAttribute('aria-pressed', 'false');
  await expect(page.getByTestId('design-price')).toHaveText(`S$${(start + 4).toFixed(2)}`);
  await page.getByTestId('design-price').tap();
  await expect(page.getByTestId('design-quote')).toContainText('Collar');
  await page.getByTestId('eye-blue').tap();
  await expect(page.getByTestId('eye-blue')).toHaveAttribute('aria-pressed', 'true');
});

test('5 name: the figurine is named before ordering', async ({ page }) => {
  await toDesign(page);
  await page.getByTestId('to-name').tap();
  await expect(page.locator('[data-screen=name]')).toBeVisible();
  await enter(page, 'pet-name', 'Rex');
  await expectEntered(page, 'pet-name', 'Rex');
  await page.getByTestId('key-done').tap();
  await expect(page.locator('[data-screen=contact]')).toBeVisible(); // checkout: how we reach the customer
  await page.getByTestId('contact-back').tap();
  await page.getByTestId('name-back').tap();
  await expect(page.locator('[data-screen=design]')).toBeVisible();
});

test('6 order: pay by PayNow or card, then the ticket, QR and the printed figurine', async ({ page }) => {
  await toDesign(page);
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Rex');
  await page.getByTestId('key-done').tap();
  await checkout(page, 'rex@example.com');
  // payment (the test servers run the fake provider): no ticket until paid
  await expect(page.getByTestId('order')).toContainText('S$39.00');
  await expect(page.getByTestId('order-ticket')).toHaveCount(0);
  await page.getByTestId('pay-card').tap();
  await expect(page.getByTestId(kiosk() ? 'pay-card-qr' : 'pay-card-open')).toBeVisible();
  await page.getByTestId('pay-paynow').tap(); // changing method replaces the payment
  await expect(page.getByTestId('pay-qr').locator('svg')).toBeVisible();
  await page.getByTestId('pay-simulate').tap();
  await expect(page.getByTestId('order-pay')).toHaveCount(0);
  await expect(page.getByTestId('order-ticket')).toContainText('PP-');
  await expect(page.getByTestId('order-qr')).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText('Rex is on the way!')).toBeVisible();
  await page.getByTestId('order-done').tap();
  await expect(page.locator('[data-screen=attract]')).toBeVisible();
});

/** To the payment step, with an email that needs the keyboard's - and _. */
async function toPayment(page: Page) {
  await toDesign(page);
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Rex');
  await page.getByTestId('key-done').tap();
  await checkout(page, 'rex_the-dog@example.com');
}

test('order: a print that could not be prepared takes no money and can be tried again', async ({ page }) => {
  let broken = true;
  await page.route(/\/kiosk\/compositions\/[^/]+$/, async (r) => {
    const res = await r.fetch();
    const body = await res.json();
    await r.fulfill({ response: res, json: broken ? { ...body, status: 'failed', previews: {}, result_url: null, error: 'Stage F failed' } : body });
  });
  await toPayment(page);
  await expect(page.getByText('We could not prepare your figurine')).toBeVisible();
  await expect(page.getByTestId('order-failed')).toContainText('You have not been charged. If it keeps failing, show ticket PP-');
  await expect(page.getByTestId('order-pay')).toHaveCount(0);
  broken = false;
  await page.getByTestId('order-retry').tap();
  await expect(page.getByTestId('order-failed')).toHaveCount(0);
  await page.getByTestId('pay-paynow').tap(); // prepared: now it can be paid for
  await expect(page.getByTestId('pay-qr').locator('svg')).toBeVisible();
});

test('contact: signing in at checkout keeps the order; the account leads back to it', async ({ page }) => {
  test.skip(kiosk(), 'a kiosk has no account screen: customers sign in at checkout only');
  const email = `back.${test.info().project.name}.${Date.now()}@example.com`;
  await toDesign(page);
  await page.getByTestId('account-button').tap(); // from the design and back to it
  await page.getByTestId('account-return').tap();
  await expect(page.locator('[data-screen=design]')).toBeVisible();
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Rex');
  await page.getByTestId('key-done').tap();
  await page.getByTestId('contact-signin').tap();
  await page.getByTestId('contact-back').tap(); // changed their mind: still at checkout
  await expect(page.getByTestId('contact-to')).toBeVisible();
  await page.getByTestId('contact-signin').tap();
  await page.getByTestId('signin-email').tap();
  await page.getByTestId('signin-to').fill(email);
  await page.getByTestId('key-done').tap();
  await page.getByTestId('signin-code').fill(await devCode(page));
  await page.getByTestId('key-done').tap();
  await expect(page.getByTestId('contact-account')).toHaveText(`We'll tell you at ${email} and in the app.`);
  await page.getByTestId('account-button').tap();
  await expect(page.getByTestId('account-return')).toContainText('Back to your order');
  await page.getByTestId('account-return').tap();
  await page.getByTestId('contact-place').tap();
  await expect(page.locator('[data-screen=order]')).toBeVisible();
});

test('7 bespoke: make it unique is a studio request with a ticket, never a Generating screen', async ({ page }) => {
  await toDesign(page);
  await page.getByTestId('make-unique').tap();
  await expect(page.locator('[data-screen=bespoke]')).toBeVisible();
  await page.getByTestId('key-done').tap(); // contact is optional
  await expect(page.getByTestId('bespoke-accepted')).toContainText("We'll message you");
  await expect(page.getByTestId('bespoke-ticket')).toContainText('PP-');
  await page.getByTestId('bespoke-done').tap();
  await expect(page.locator('[data-screen=attract]')).toBeVisible();
});

test('8 contact: a guest gives an email or phone; creating an account at checkout signs them in and owns the order', async ({ page }) => {
  await toDesign(page);
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Momo');
  await page.getByTestId('key-done').tap();
  await expect(page.locator('[data-screen=contact]')).toBeVisible();
  await page.getByTestId('contact-phone').tap();
  await enter(page, 'contact-to', '12');
  await page.getByTestId('contact-place').tap();
  await expect(page.getByTestId('order-error')).toContainText('phone number'); // refused by the server, said on screen
  // switch to email and ask for an account with it: a code, then the order goes as that account
  await page.getByTestId('contact-email').tap();
  if (kiosk()) for (let i = 0; i < 2; i++) await page.getByTestId('key-backspace').tap();
  const email = `momo.${test.info().project.name}.${Date.now()}@example.com`;
  if (kiosk()) await typeOnKeyboard(page, email);
  else await page.getByTestId('contact-to').fill(email);
  await page.getByTestId('contact-create-box').check();
  await page.getByTestId('contact-place').tap();
  const code = await devCode(page);
  await enter(page, 'signin-code', code);
  await page.getByTestId('key-done').tap();
  await expect(page.locator('[data-screen=order]')).toBeVisible();
  await page.getByTestId('pay-paynow').tap();
  await page.getByTestId('pay-simulate').tap();
  await expect(page.getByTestId('order-ticket')).toContainText('PP-');
  if (kiosk()) {
    await page.getByTestId('order-done').tap(); // a kiosk forgets the customer with the session
    await expect(page.locator('[data-screen=attract]')).toBeVisible();
    return;
  }
  await page.getByTestId('account-button').tap();
  await expect(page.getByTestId('account-email')).toHaveText(email);
  await expect(page.getByTestId('account-orders')).toContainText('Momo');
});

test('9 account: sign in with a code, profile, phone, Google, orders, sign out, delete', async ({ page }) => {
  test.skip(kiosk(), 'a kiosk has no account screen: customers sign in at checkout only');
  const email = `sam.${test.info().project.name}.${Date.now()}@example.com`;
  await page.goto('/');
  await page.getByTestId('account-button').tap();
  await page.getByTestId('signin-email').tap();
  await page.getByTestId('signin-to').fill(email);
  await page.getByTestId('key-done').tap();
  await page.getByTestId('signin-code').fill(await devCode(page));
  await page.getByTestId('key-done').tap();
  await expect(page.getByTestId('account-email')).toHaveText(email);
  await page.getByTestId('account-name').fill('Sam');
  await page.getByTestId('account-name-save').tap();
  await expect(page.locator('[data-screen=account] h1')).toContainText('Sam');
  // a phone, proven with a code
  const phone = `9${String(Date.now()).slice(-7)}`;
  await page.getByTestId('account-add-phone').tap();
  await page.getByTestId('account-add-to').fill(phone);
  await page.getByTestId('key-done').tap();
  await page.getByTestId('account-add-code').fill(await devCode(page, 'account-dev-code'));
  await page.getByTestId('key-done').tap();
  await expect(page.getByTestId('account-phone')).toHaveText(`+65${phone}`);
  // the sign-in is remembered by the app
  await page.reload();
  await page.getByTestId('account-button').tap();
  await expect(page.getByTestId('account-email')).toHaveText(email);
  // sign out, then Google with the same email: the same account
  await page.getByTestId('account-sign-out').tap();
  await page.evaluate((e) => localStorage.setItem('pp-fake-email', e), email);
  await page.getByTestId('signin-google').tap();
  await expect(page.getByTestId('account-email')).toHaveText(email);
  await expect(page.getByTestId('account-phone')).toHaveText(`+65${phone}`);
  await expect(page.getByTestId('account-unlink-google')).toBeVisible();
  await page.getByTestId('account-unlink-google').tap();
  await expect(page.getByTestId('account-link-google')).toBeVisible();
  // delete it
  await page.getByTestId('account-delete').tap();
  await page.getByTestId('account-delete-confirm').tap();
  await expect(page.getByTestId('account-notice')).toContainText('deleted');
  await expect(page.getByTestId('signin-email')).toBeVisible();
});

test('phone result page opens from the QR link', async ({ page, request }) => {
  const url = await resultUrl(page, request);
  await page.goto(new URL(url).pathname);
  await expect(page.getByTestId('phone-result')).toContainText('Sunny');
  await expect(page.getByText('Download 3D file')).toBeVisible();
});

test('idle: "Still there?" countdown, then the session is wiped', async ({ page }) => {
  test.skip(!kiosk(), 'kiosk mode only');
  await page.goto('/?idle=6&countdown=4'); // the 90 s + 15 s policy, shortened
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-dog').tap();
  await expect(page.getByTestId('still-there')).toBeVisible({ timeout: 20_000 });
  await page.getByTestId('still-there-stay').tap();
  await expect(page.getByTestId('still-there')).toBeHidden();
  await expect(page.getByTestId('still-there')).toBeVisible({ timeout: 20_000 });
  await expect(page.locator('[data-screen=attract]')).toBeVisible({ timeout: 20_000 });
});

test('idle: a customer paying on their phone is not wiped; an abandoned payment is', async ({ page }) => {
  test.skip(!kiosk(), 'kiosk mode only');
  await page.goto('/?idle=8&countdown=3&paywait=20');
  await page.getByTestId('attract').tap();
  await page.getByTestId('species-dog').tap();
  await page.getByTestId('breed-corgi_pembroke').tap();
  await page.getByTestId('to-name').tap();
  await enter(page, 'pet-name', 'Rex');
  await page.getByTestId('key-done').tap();
  await checkout(page, 'a@b.co');
  await page.getByTestId('pay-paynow').tap();
  await expect(page.getByTestId('pay-qr')).toBeVisible();
  await page.waitForTimeout(14_000); // past idle + countdown
  await expect(page.getByTestId('pay-qr')).toBeVisible();
  await expect(page.getByTestId('still-there')).toBeHidden();
  await expect(page.getByTestId('still-there')).toBeVisible({ timeout: 30_000 }); // the wait for the payment is over
  await expect(page.locator('[data-screen=attract]')).toBeVisible({ timeout: 20_000 });
});

test('offline: "Back in a moment" while the API is down, auto-recovers', async ({ page }) => {
  await page.goto('/');
  await page.route('**/api/v1/health', (r) => r.abort());
  await expect(page.getByTestId('offline')).toBeVisible({ timeout: 15_000 });
  await page.unroute('**/api/v1/health');
  await expect(page.getByTestId('offline')).toBeHidden({ timeout: 15_000 });
});

test('staff panel opens with five corner taps and shows release and health, no generation controls', async ({ page }) => {
  test.skip(!kiosk(), 'kiosk mode only');
  await page.goto('/');
  for (let i = 0; i < 5; i++) await page.getByTestId('staff-corner').tap();
  await expect(page.getByTestId('staff-panel')).toBeVisible();
  await typeOnKeyboard(page, 'x');
  await page.getByTestId('key-done').tap();
  await expect(page.getByText('PIN not accepted')).toBeVisible();
  await page.getByTestId('key-backspace').tap();
  await typeOnKeyboard(page, 'staffpin');
  await page.getByTestId('key-done').tap();
  await expect(page.getByTestId('staff-ops')).toContainText('Library release');
  await expect(page.getByTestId('ops-release')).toContainText('release-dog-');
  await expect(page.getByRole('button', { name: /retry|generate/i })).toHaveCount(0);
  await page.getByTestId('staff-close').tap();
  await expect(page.getByTestId('staff-panel')).toBeHidden();
  // the PIN is asked for every time, can have digits, and is not kept on the kiosk
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain('staffpin');
  for (let i = 0; i < 5; i++) await page.getByTestId('staff-corner').tap();
  await expect(page.getByTestId('staff-ops')).toHaveCount(0);
  // every key is inside the keyboard, the 0 of a PIN among them
  const board = (await page.getByTestId('keyboard').boundingBox())!;
  for (const k of await page.getByTestId('keyboard').locator('button').all()) {
    const b = (await k.boundingBox())!;
    expect(b.x).toBeGreaterThanOrEqual(board.x);
    expect(b.x + b.width).toBeLessThanOrEqual(board.x + board.width);
    expect(b.width).toBeGreaterThanOrEqual(36);
  }
  await typeOnKeyboard(page, '2460');
  await expect(page.getByTestId('staff-token')).toContainText('••••');
});

test('staff panel: a failed order is prepared again, not reprinted', async ({ page }) => {
  test.skip(!kiosk(), 'kiosk mode only');
  const order = { composition_id: 'c_failed', ticket: 'PP-1234', pet_name: 'Rex', species: 'dog', status: 'failed', created_at: new Date().toISOString(), thumbnail_url: null };
  let prepared = false;
  await page.route('**/kiosk/ops', async (r) => {
    const res = await r.fetch();
    await r.fulfill({ response: res, json: { ...(await res.json()), orders: [{ ...order, status: prepared ? 'exporting' : 'failed' }] } });
  });
  await page.route('**/compositions/c_failed/export', (r) => {
    prepared = true;
    return r.fulfill({ status: 202, json: { composition_id: 'c_failed', job_id: 'j_2', ticket: 'PP-1234', queue_position: 1 } });
  });
  await page.goto('/');
  for (let i = 0; i < 5; i++) await page.getByTestId('staff-corner').tap();
  await typeOnKeyboard(page, 'staffpin');
  await page.getByTestId('key-done').tap();
  await expect(page.getByTestId('reprint-PP-1234')).toHaveCount(0);
  await page.getByTestId('prepare-PP-1234').tap();
  await expect(page.getByTestId('ops-order-PP-1234')).toContainText('exporting');
});
