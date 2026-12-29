import { useEffect, useRef, useState } from 'react'
import film from '../assets/film.mp4'
import filmWithMp3 from '../assets/film-mp3.mp4'
import poster from '../assets/film.jpg'
import { BigPlay } from './BigPlay.tsx'
import { Dialog } from './Dialog.tsx'

const LINK = '#film'
// What the voice says. The film shows the same words, but only as part of the picture.
const STORY =
  'When a cluster breaks, everything looks guilty. FirstFault is an AI agent that finds what broke first. An incident from a public benchmark, with 674,000 rows of data. Plain code sums them up in 51 dated facts. Five services show a warning. So what broke first? The model follows the evidence, and lists its suspects. Then it has to say what became of every one. The cause: a CPU stress test that never raised a warning. The benchmark’s own agent blamed a victim, in all three runs. On 28 locked incidents, the standard agent scores 33%. FirstFault scores 73%, with the same model. But most of that lead is one rule in the prompt: blame what was edited, not what was restarted. But here is the twist: the benchmark itself has a flaw. In 8 incidents, the edit that it blames never took effect. The standard agent even said so, and got zero points. On the 15 incidents with a sound answer, it’s 49% against 83%. You can try it in a minute, on a made-up outage. It shows what was changed, how the failure spread, and the evidence. It also works on your own cluster. It only reads, and changes nothing. FirstFault. Find what broke first.'

type State = 'waiting' | 'started' | 'unplayable'

/** A link and the film that it opens. Other pages can use the same link. */
export function Film({ className }: { className: string }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const video = useRef<HTMLVideoElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const [state, setState] = useState<State>('waiting')

  const play = () => {
    // Browsers refuse to start a film with sound unless someone clicked. Then the button stays.
    video.current?.play().catch((error: DOMException) => {
      if (error.name === 'NotSupportedError') setState('unplayable')
    })
  }

  const open = () => {
    if (!dialog.current || dialog.current.open) return
    dialog.current.showModal()
    button.current?.focus()
    play()
  }

  useEffect(() => {
    const follow = () => (window.location.hash === LINK ? open() : dialog.current?.close())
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
    <>
      <a href={LINK} onClick={open} className={className}>
        Watch the film
      </a>
      <Dialog dialog={dialog} title="FirstFault in 98 seconds" size="max-w-6xl" onClose={leave}>
        <div className="relative">
          <video
            ref={video}
            controls
            playsInline
            preload="none"
            poster={poster}
            width="1920"
            height="1080"
            aria-label="The film"
            aria-describedby="film-story"
            onPlaying={() => setState('started')}
            className="h-auto max-h-[80dvh] w-full bg-slate-950"
          >
            <source src={film} type='video/mp4; codecs="avc1.640028, mp4a.40.2"' />
            {/* For browsers without AAC sound, such as the one in VS Code. */}
            <source src={filmWithMp3} type='video/mp4; codecs="avc1.64001f, mp3"' />
          </video>
          {state !== 'started' && (
            <div className="absolute inset-0 grid place-items-center bg-slate-950/50 text-base">
              {state === 'waiting' ? (
                <BigPlay ref={button} label="Play the film" detail="With sound" onClick={play} />
              ) : (
                <a
                  href={film}
                  download="firstfault.mp4"
                  className="rounded-full bg-white px-6 py-4 font-semibold text-slate-950"
                >
                  This browser can’t play it. Download the film
                </a>
              )}
            </div>
          )}
        </div>
        <p id="film-story" className="sr-only">
          {STORY}
        </p>
      </Dialog>
    </>
  )
}
