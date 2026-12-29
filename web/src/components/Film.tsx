import { useEffect, useRef } from 'react'
import film from '../assets/film.mp4'
import poster from '../assets/film.jpg'
import { Dialog } from './Dialog.tsx'

const LINK = '#film'
// For people who can't see the film. It has no sound.
const STORY =
  'When a cluster breaks, everything looks guilty. In an incident from a public benchmark, code sums up 674,139 rows of data in 51 dated facts, and five services show a warning. The model lists its suspects and says what became of each. The cause is a CPU stress test that never raised a warning, while the benchmark’s own agent blamed a victim in all three runs. On 28 locked incidents, the standard agent scores 33% and FirstFault 73%. But one rule adds 37 of these points, the tools add 10, and four separate steps cost 7. At the end, a demo solves a made-up outage and shows its cause, a mistyped port, on a page.'

/** Opens by its link, so that other pages can link to it too. */
export function Film() {
  const dialog = useRef<HTMLDialogElement>(null)
  const video = useRef<HTMLVideoElement>(null)

  useEffect(() => {
    const follow = () => {
      if (window.location.hash !== LINK || dialog.current?.open) return
      dialog.current?.showModal()
      // A browser may refuse to start it without a click. Then it waits for one.
      video.current?.play().catch(() => undefined)
    }
    follow()
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])

  const leave = () => {
    video.current?.pause()
    // Otherwise, the same link would do nothing the next time.
    window.history.replaceState(null, '', window.location.pathname)
  }

  return (
    <Dialog dialog={dialog} title="FirstFault in 80 seconds" size="max-w-6xl" onClose={leave}>
      <video
        ref={video}
        controls
        muted
        playsInline
        preload="none"
        poster={poster}
        width="1920"
        height="1080"
        aria-label="The film, without sound"
        aria-describedby="film-story"
        className="h-auto max-h-[80dvh] w-full bg-slate-950"
      >
        <source src={film} type="video/mp4" />
      </video>
      <p id="film-story" className="sr-only">
        {STORY}
      </p>
    </Dialog>
  )
}
