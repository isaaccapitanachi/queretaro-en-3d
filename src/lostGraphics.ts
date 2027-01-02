import type { Visit } from './types'

/**
 * A phone short on memory takes the graphics away from a page, usually when the visitor switches apps. Most of the
 * time it gives them back and three.js draws everything again. When it does not, the game opens again just as it was.
 * This is the game's version of a file I proposed for México 3D: https://github.com/CoyStan/mexico-3d/pull/50
 */

// How long to wait for the graphics, in milliseconds
const PATIENCE_MS = 4000
// Twice in five minutes means the phone is short on memory: opening again without asking would never end
const AGAIN_MS = 5 * 60_000
const KEY = 'q3d-visit'

interface Saved {
  at?: number
  visit?: Visit
}

/** What this tab remembers. Some browsers do not let a page save anything. */
function read(): Saved {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? '{}') as Saved
  } catch {
    return {}
  }
}

function write(value: Saved): boolean {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(value))
    return read().at === value.at
  } catch {
    return false
  }
}

/** The visit to go on with, if the page had to be opened again. It is handed over only once. */
export function resumeVisit(): Visit | undefined {
  const { at, visit } = read()
  if (visit) write({ at })
  return visit
}

export function keepGraphics(canvas: HTMLCanvasElement, currentVisit: () => Visit): void {
  let lost = false
  let timer: number | undefined
  const openAgain = () => {
    const again = Date.now() - (read().at ?? 0) < AGAIN_MS
    const saved = write({ at: Date.now(), visit: currentVisit() })
    // If the last time cannot be remembered, better ask
    if (again || !saved) ask()
    else location.reload()
  }
  const check = () => {
    window.clearTimeout(timer)
    // No hurry while nobody is looking, and the phone could take them away again
    if (lost && !document.hidden) timer = window.setTimeout(openAgain, PATIENCE_MS)
  }
  canvas.addEventListener('webglcontextlost', () => {
    lost = true
    check()
  })
  canvas.addEventListener('webglcontextrestored', () => {
    lost = false
    check()
  })
  document.addEventListener('visibilitychange', check)
}

function ask(): void {
  const notice = document.createElement('div')
  notice.className = 'credits-modal'
  notice.setAttribute('role', 'alertdialog')
  notice.setAttribute('aria-labelledby', 'lost-graphics')
  notice.innerHTML = `
    <div class="credits-card">
      <p id="lost-graphics">El celular pausó la ciudad para liberar memoria.</p>
      <button type="button" class="start-play-btn">Abrir de nuevo</button>
    </div>`
  const button = notice.querySelector('button')!
  button.addEventListener('click', () => location.reload())
  document.body.append(notice)
  button.focus()
}
