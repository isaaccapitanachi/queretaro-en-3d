/**
 * On a phone, Back closes whatever is open instead of leaving the game: each open menu, popup or map takes one
 * history step. This is the game's version of a file I proposed for México 3D:
 * https://github.com/CoyStan/mexico-3d/pull/50
 */

// How to close each thing that is open, bottom to top, and how many history steps they have taken so far. After a
// reload nothing is open anymore, but its steps are still there.
const shown: (() => void)[] = []
let steps: number = history.state?.steps ?? 0
// How many steps will be left while the browser is on its way back, and whether a settle() is already queued
let going: number | undefined
let waiting = false

/** Adds or removes the steps that are missing. Everything that changes at the same moment counts together. */
function settle(): void {
  waiting = false
  if (going !== undefined) return
  for (; steps < shown.length; steps++) {
    // Each step notes how many things stay open when coming back to it
    history.replaceState({ ...history.state, shown: steps }, '')
    history.pushState({ steps: steps + 1 }, '')
  }
  if (steps > shown.length) {
    going = shown.length
    history.go(going - steps)
  }
}

if (steps) queueMicrotask(settle)

window.addEventListener('popstate', ({ state }) => {
  if (going !== undefined) {
    steps = going
    going = undefined
    // Something else may have opened in the meantime
    settle()
    return
  }
  // A step without a note is not ours
  const left: number = state?.shown ?? shown.length
  if (shown.length <= left) return
  steps = left
  for (const close of shown.splice(left).reverse()) close()
})

/**
 * Takes the function that hides something. Returns another one: call it with `true` whenever that thing is shown and
 * with `false` whenever it is hidden, no matter how. Repeating it does nothing.
 */
export function closeWithBack(close: () => void): (open: boolean) => void {
  return (open) => {
    const place = shown.indexOf(close)
    if (open === place >= 0) return
    if (open) shown.push(close)
    else shown.splice(place, 1)
    if (!waiting) queueMicrotask(settle)
    waiting = true
  }
}
