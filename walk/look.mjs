// How the page looks at the sizes that matter: the rules a to g of entry 78 of docs/decisions.md,
// measured in a real Chrome. The walk runs this and is red if one rule is broken. Every number is
// printed, also the good ones. Alone, on this Mac:   ./walk/run.sh look

import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

export const PAGE = 'http://127.0.0.1:8020/'
export const SERVICE = 'http://127.0.0.1:8010/'
export const PHONES = [[320, 568], [360, 740], [390, 844], [412, 850]]
export const SIDEWAYS = [[740, 360], [844, 390]]
const SIDE = 16 // px from the edge to every text
const SMALLEST = 28 // px of a seat, for a finger
export const BAR_AT_MOST = 25 // percent of the height
const RUSH_AT_MOST = 620 // px at 1470 px, after a rush
const DARK = 'rgb(18, 49, 77)' // the chosen evening

// Runs inside the page.
const isAboveBar = (seat) => {
  const bar = document.querySelector('.stays').getBoundingClientRect()
  return seat.getBoundingClientRect().bottom <= bar.top
}

export async function look(chrome) {
  const broken = []
  const rule = (letter, size, what, value, good) => {
    if (!good) broken.push(`${letter} at ${size}: ${what} ${value}`)
    console.log(`  ${good ? 'ok ' : 'RED'}  ${letter}  ${size.padEnd(10)} ${what}: ${value}`)
  }
  const visit = async (width, height, phone, asleep, before) => {
    const context = await chrome.newContext({
      viewport: { width, height },
      isMobile: phone,
      hasTouch: phone,
      deviceScaleFactor: 4, // so that the middle of a mark can be measured
    })
    context.setDefaultTimeout(15_000)
    const page = await context.newPage()
    if (before) await before(page)
    if (asleep) await page.route(`${SERVICE}**`, () => {}) // no answer ever comes
    await page.goto(PAGE)
    if (asleep) return page
    await page.getByRole('gridcell', { name: /, free$/ }).first().waitFor()
    return page
  }
  const lastEvening = async (page) => {
    await page.getByRole('radio').last().check({ force: true })
    await page.getByRole('gridcell', { name: /, free$/ }).first().waitFor()
  }
  const reader = await (await chrome.newContext()).newPage() // reads the points of a picture

  // The white mark in a coloured box: where is its middle? In percent of the box, from the middle.
  const mark = async (box) => {
    const picture = (await box.screenshot({ animations: 'disabled' })).toString('base64')
    return reader.evaluate(async (picture) => {
      const image = new Image()
      image.src = `data:image/png;base64,${picture}`
      await image.decode()
      const { width, height } = image
      const paper = new OffscreenCanvas(width, height).getContext('2d')
      paper.drawImage(image, 0, 0)
      const points = paper.getImageData(0, 0, width, height).data
      const isWhite = (x, y) => {
        const at = (y * width + x) * 4
        return Math.min(points[at], points[at + 1], points[at + 2]) >= 135 // half white, half dark
      }
      // The picture is cut at whole px and the box is not. So the box is where the colour is.
      const edges = (isInside) => {
        const seen = { x: [Infinity, -Infinity], y: [Infinity, -Infinity] }
        for (let y = 0; y < height; y += 1) {
          for (let x = 0; x < width; x += 1) {
            if (!isInside(x, y)) continue
            seen.x = [Math.min(seen.x[0], x), Math.max(seen.x[1], x)]
            seen.y = [Math.min(seen.y[0], y), Math.max(seen.y[1], y)]
          }
        }
        return seen
      }
      const box = edges((x, y) => !isWhite(x, y))
      const isIn = (at, [from, to], part) => at > from + part * (to - from) && at < to - part * (to - from)
      // Outside its round corners it is white too, so they do not count.
      const mark = edges((x, y) => {
        const inside = isIn(x, box.x, 0.05) && isIn(y, box.y, 0.05)
        return inside && (isIn(x, box.x, 0.15) || isIn(y, box.y, 0.15)) && isWhite(x, y)
      })
      if (mark.x[0] === Infinity) return null
      const away = (one, all) => ((one[0] + one[1] - all[0] - all[1]) / 2 / (all[1] - all[0] + 1)) * 100
      return { x: away(mark.x, box.x), y: away(mark.y, box.y) }
    }, picture)
  }
  const middleOf = async (letter, size, what, box) => {
    const at = await mark(box)
    const away = at ? Math.max(Math.abs(at.x), Math.abs(at.y)) : Infinity
    const value = at ? `${at.x.toFixed(1)} % across, ${at.y.toFixed(1)} % down` : 'there is none'
    rule(letter, size, what, value, away <= 2)
  }

  // Where does every heading and every paragraph begin? Without the ones in the middle of the page.
  const texts = async (page, size, when) => {
    const all = await page.evaluate(() =>
      [...document.querySelectorAll('h1, h2, h3, p')].flatMap((one) => {
        const words = one.textContent.trim()
        const style = getComputedStyle(one)
        const hidden = style.clipPath !== 'none' || one.closest('.unseen') || !one.getClientRects()[0]
        if (!words || hidden || style.textAlign === 'center') return []
        const range = document.createRange()
        range.selectNodeContents(one)
        const lefts = [...range.getClientRects()].filter((r) => r.width > 0).map((r) => r.left)
        return [{ words: words.slice(0, 25), left: Math.min(...lefts) }]
      }),
    )
    const wrong = all.filter(({ left }) => Math.abs(left - SIDE) > 0.5)
    const value = wrong.length
      ? wrong.map(({ words, left }) => `"${words}" at ${left.toFixed(1)}`).join(', ')
      : `all ${all.length} at ${SIDE} px`
    rule('c', size, `the texts begin ${when}`, value, all.length > 0 && wrong.length === 0)
  }

  const barFits = async (page, size, when) => {
    const { width } = page.viewportSize()
    const { share, cut, count, covered } = await page.evaluate((side) => {
      const bar = document.querySelector('.stays')
      if (!bar) return { share: 0, cut: [], count: 0, covered: 'everything' }
      const box = bar.getBoundingClientRect()
      const buttons = [...bar.querySelectorAll('button')]
      const over = buttons.map((one) => {
        const { top, bottom, left, right } = one.getBoundingClientRect()
        const end = Math.min(box.bottom, innerHeight)
        return Math.max(bottom - end, box.top - top, right - innerWidth + side, side - left)
      })
      const cut = over.filter((px) => px > 0.1)
      // Nothing may lie over the seat and its time.
      const covered = [...bar.querySelectorAll('.place, .time')].filter((one) => {
        const { x, y, width, height } = one.getBoundingClientRect()
        return [y + height * 0.2, y + height * 0.8].some(
          (at) => document.elementFromPoint(x + width / 2, at) !== one,
        )
      })
      return {
        share: (box.height / innerHeight) * 100,
        cut,
        count: buttons.length,
        covered: covered.map((one) => one.textContent).join(' and '),
      }
    }, width <= 430 ? SIDE : 0)
    rule('f', size, `the bar ${when}`, `${share.toFixed(1)} percent`, share > 0 && share < BAR_AT_MOST + 0.1)
    const value = cut.length ? `${cut.length} of ${count} cut, by ${Math.max(...cut).toFixed(0)} px` : `none of ${count} cut`
    rule('f', size, `its buttons ${when}`, value, count > 0 && cut.length === 0)
    rule('f', size, `the seat and its time ${when}`, covered ? `${covered} is covered` : 'in sight', !covered)
  }

  for (const [width, height] of [...PHONES, ...SIDEWAYS]) {
    const size = `${width} x ${height}`
    const page = await visit(width, height, true)
    const phone = width <= 430

    if (phone) await texts(page, size, 'at the start')
    // width, and not innerWidth: if a page is too wide, a phone zooms out, and innerWidth grows too.
    const seats = await page.evaluate((width) => {
      const field = document.querySelector('.field').getBoundingClientRect()
      const all = [...document.querySelectorAll('.hall .seat')].map((one) => one.getBoundingClientRect())
      return {
        left: Math.min(...all.map((r) => r.left)) - field.left,
        right: field.right - Math.max(...all.map((r) => r.right)),
        smallest: Math.min(...all.map((r) => Math.min(r.width, r.height))),
        wider: document.documentElement.scrollWidth - width,
      }
    }, width)
    const { left, right, smallest, wider } = seats
    const value = `${left.toFixed(1)} px left, ${right.toFixed(1)} px right`
    rule('c', size, 'space beside the seats', value, Math.abs(left - right) <= 1)
    rule('c', size, 'the smallest seat', `${smallest.toFixed(1)} px`, smallest >= SMALLEST - 0.01)
    rule('c', size, 'the page is wider than the screen', `${wider} px`, wider <= 0)

    const row = await page.evaluate((width) => {
      const box = document.querySelector('.evenings').getBoundingClientRect()
      const cards = [...document.querySelectorAll('.evening')].map((one) => one.getBoundingClientRect())
      const last = cards.findLast((r) => r.left < width)
      const narrow = [...document.querySelectorAll('.face')].filter((one) => one.scrollWidth > one.clientWidth)
      return {
        from: box.left,
        to: width - box.right,
        seen: width - last.left,
        wide: last.width,
        narrow: narrow.length,
      }
    }, width)
    const edges = `${row.from.toFixed(0)} px left, ${row.to.toFixed(0)} px right`
    rule('d', size, 'the row of evenings, away from the edges', edges, row.from <= 0 && row.to <= 0)
    // Cut means: at least 8 px of the card are there, and at least 8 px are not.
    const isCut = row.seen >= 8 && row.wide - row.seen >= 8
    rule('d', size, 'the last card', `${row.seen.toFixed(0)} of ${row.wide.toFixed(0)} px`, isCut)
    rule('d', size, 'cards with too long words', row.narrow, row.narrow === 0)
    await middleOf('b', size, 'the check mark of the legend', page.locator('.legend .yours'))

    // A tap on a free seat that is just above the lower edge of the screen.
    await lastEvening(page)
    const label = await page.getByRole('gridcell', { name: /^Row [EF], .*, free$/ }).first().getAttribute('aria-label')
    const id = await page.getByRole('gridcell', { name: label, exact: true }).getAttribute('data-id')
    const seat = page.locator(`.hall [data-id="${id}"]`)
    const spot = await seat.evaluate((one) => {
      scrollBy(0, one.getBoundingClientRect().bottom - innerHeight + 2)
      const { x, y, width, height } = one.getBoundingClientRect()
      return { x: x + width / 2, y: y + height / 2 }
    })
    await page.touchscreen.tap(spot.x, spot.y)
    await page.locator('.stays').waitFor()
    await page.waitForTimeout(700) // the seat moves up, and a busy computer needs longer
    for (let n = 0; n < 50 && !(await seat.evaluate(isAboveBar)); n += 1) {
      await page.waitForTimeout(100)
    }
    const where = await seat.evaluate((one) => {
      const { top, bottom } = one.getBoundingClientRect()
      const bar = document.querySelector('.stays').getBoundingClientRect().top
      return {
        above: bar - bottom,
        top,
        chosen: one.classList.contains('chosen'),
        colour: getComputedStyle(one).backgroundColor,
        says: one.getAttribute('aria-label'),
      }
    })
    const place = `${where.above.toFixed(0)} px above the bar`
    rule('e', size, 'the seat after a tap', place, where.above >= 0 && where.top >= 0)
    rule('a', size, 'the clicked seat', where.colour, where.colour === DARK)
    rule('a', size, 'a screen reader hears', where.says, where.says.endsWith(', chosen, not held yet'))
    if (where.chosen) await middleOf('a', size, 'its white point', seat)
    else rule('a', size, 'its white point', 'there is none', false)
    if (phone) await texts(page, size, 'after a tap')
    await barFits(page, size, 'after a tap')
    await page.context().close()
  }

  // One buyer with a rush and a hold. The same page then gets every size.
  const page = await visit(1470, 830, false)
  const words = await page.locator('.field .legend li').allTextContents()
  rule('a', '1470 x 830', 'the legend', words.join(' '), words.join(' ') === 'Free Held Booked Chosen Yours')
  await lastEvening(page)
  const start = page.getByRole('button', { name: 'Start the rush' })
  const top = () => start.evaluate((one) => one.getBoundingClientRect().top + scrollY)
  const before = await top()
  // A made-up answer, the worst one for the height: some are told no before the winner hears yes, and
  // one gets no answer. So every sentence is there. The other parts of the walk do real rushes.
  await page.route('**/rush', (route) => {
    const buyers = Array.from({ length: 50 }, (_, n) => ({
      buyer: n + 1,
      result: n === 9 ? 'won' : n === 49 ? 'no answer' : 'lost',
      ms: n === 49 ? null : 1_202 + n * 37,
    }))
    const headers = { 'access-control-allow-origin': '*' }
    return route.fulfill({ headers, json: { buyers, seat_is_free: false } })
  })
  await start.click()
  await page.locator('.picture .sentence[role=status]').getByText(/^Buyer 10 had the seat/).waitFor()
  const high = await page.locator('.rush').evaluate((one) => one.getBoundingClientRect().height)
  rule('g', '1470 x 830', 'the rush box after a rush', `${high.toFixed(0)} px`, high <= RUSH_AT_MOST)
  const moved = (await top()) - before
  rule('g', '1470 x 830', '"Start the rush" moved by', `${moved.toFixed(1)} px`, moved === 0)

  await page.getByRole('gridcell', { name: /, free$/ }).first().click()
  await page.locator('.column').getByRole('button', { name: 'Go on as a guest' }).click()
  await page.locator('.now').getByText('Held for').waitFor()
  const mine = page.locator('.hall .yours')
  await middleOf('b', '1470 x 830', 'the check mark on the seat', mine)
  for (const [width, height] of [...PHONES, [430, 932], ...SIDEWAYS]) {
    const size = `${width} x ${height}`
    await page.setViewportSize({ width, height })
    if (width <= 430) await texts(page, size, 'with a rush and a hold')
    await barFits(page, size, 'with a hold')
  }
  // A sentence stands above the hold: no other seat can be chosen now (entry 85). All the other
  // sentences are measured in bar.mjs.
  await page.getByRole('gridcell', { name: /, free$/ }).last().click()
  await page.locator('.now').getByText('First confirm this seat, or let it go.').waitFor()
  for (const [width, height] of [...PHONES, ...SIDEWAYS]) {
    await page.setViewportSize({ width, height })
    await barFits(page, `${width} x ${height}`, 'with a hold and a sentence')
  }

  // The texts of the other states, at the size of a common phone.
  const [width, height] = PHONES[1]
  const size = `${width} x ${height}`
  await page.setViewportSize({ width, height })
  await texts(page, size, 'below a sentence')
  await page.locator('.column').getByRole('button', { name: 'Confirm' }).click()
  await page.getByRole('heading', { name: 'Your ticket' }).waitFor()
  await texts(page, size, 'with a ticket')
  await page.locator('.column').getByRole('button', { name: 'Log out' }).click()
  await page.locator('.column').getByRole('button', { name: 'Sign up' }).click()
  await page.locator('.column').getByRole('button', { name: 'Sign up' }).click()
  await page.locator('#name-wrong').waitFor()
  await texts(page, size, 'in a form with mistakes')
  const asleep = await visit(width, height, true, true)
  await asleep.locator('.message').getByText('The service is waking up.').waitFor()
  await asleep.getByText('A recorded rush').waitFor()
  await texts(asleep, size, 'while the service sleeps')
  await asleep.context().close()
  await page.context().close()

  // Entry 80. A made-up service: the seat A 2 is booked, and the second evening begins in three
  // seconds. Its list is sent only once, so that this evening stays on the screen.
  let lists = 0
  const headers = { 'access-control-allow-origin': '*' }
  const other = await visit(...PHONES[0], false, false, async (page) => {
    const answer = (route, json) => route.fulfill({ headers, json })
    await page.route(/\/shows$/, (route) => {
      lists += 1
      if (lists > 1) return // no answer
      const evenings = [1, 2, 3].map((id) => {
        const starts = Date.now() + (id === 2 ? 3_000 : id * 86_400_000)
        const starts_at = new Date(starts).toISOString()
        return { id, title: 'The Evening Show', starts_at, free_seats: 199 }
      })
      return answer(route, evenings)
    })
    await page.route(/\/shows\/\d+\/seats$/, (route) => {
      const seats = Array.from({ length: 200 }, (_, n) => ({
        id: n + 1,
        row: 'ABCDEFGHIJ'[Math.floor(n / 20)],
        number: (n % 20) + 1,
        state: n === 1 ? 'booked' : 'free',
      }))
      return answer(route, seats)
    })
  })
  await other.getByRole('gridcell', { name: 'Row A, seat 2, booked' }).click()
  await other.locator('.now').getByText('A 2 is booked.').waitFor()
  for (const [width, height] of [...PHONES, ...SIDEWAYS]) {
    await other.setViewportSize({ width, height })
    const said = await other.locator('.stays p').evaluateAll((all) =>
      all
        .filter((one) => one.getClientRects().length > 0)
        .map((one) => one.textContent.replaceAll('\u00a0', ' ')), // no line ends at this space
    )
    const good = said.length === 1 && said[0].startsWith('A 2 is booked.')
    rule('f', `${width} x ${height}`, 'the bar after a tap on a booked seat', said.join(' | '), good)
  }

  // With a mouse: an evening that one can choose gets a dark border, and one that has begun does not.
  await other.setViewportSize({ width: 1470, height: 830 })
  await other.locator('.evening input:disabled').waitFor({ state: 'attached' })
  const border = async (n) => {
    const face = other.locator('.face').nth(n)
    await face.hover()
    return face.evaluate((one) => getComputedStyle(one).borderTopColor)
  }
  const open = await border(2)
  rule('d', '1470 x 830', 'an evening below the mouse', open, open === DARK)
  const begun = await border(1)
  rule('d', '1470 x 830', 'one that has begun, below the mouse', begun, begun !== DARK)
  await other.context().close()
  await reader.context().close()
  return broken
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const chrome = await chromium.connectOverCDP(process.env.CHROME_AT)
  const broken = await look(chrome).finally(() => chrome.close())
  console.log(broken.length ? `RED: ${broken.length} rules are broken` : 'GREEN: every rule is kept')
  process.exitCode = broken.length ? 1 : 0
}
