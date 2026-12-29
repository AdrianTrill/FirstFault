import answer from '../assets/live-answer.png'
import recording from '../assets/live.mp4'

export function LiveCluster() {
  return (
    <section id="live" className="bg-slate-50 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto grid max-w-7xl items-start gap-x-16 gap-y-10 lg:grid-cols-[1fr_1.4fr]">
        <div className="space-y-4 text-pretty lg:sticky lg:top-16">
          <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            On your own cluster
          </h2>
          <p className="text-lg">
            One command investigates a running cluster. It only reads, with <code>kubectl</code>,
            and changes nothing.
          </p>
          <p>
            In the recording, someone has mistyped one port in the settings of Google’s demo shop,
            so the cart service can’t reach its database. The home page answers with error 500.
          </p>
          <p>
            Kubernetes only shows how things are now. FirstFault rebuilds what was edited from old
            replica sets, events and edit records, and puts it on one timeline with the logs.
          </p>
          <a
            className="inline-flex min-h-11 items-center rounded-full bg-slate-900 px-5 text-sm font-semibold text-white transition-[background-color,scale] duration-150 hover:bg-slate-700 active:scale-97"
            href="https://github.com/AdrianTrill/FirstFault#use-it-on-your-own-cluster"
          >
            How to use it
          </a>
        </div>
        <figure>
          <video
            controls
            playsInline
            preload="none"
            poster={answer}
            width="906"
            height="1108"
            aria-label="Recording of a terminal. The shop answers with error 500. After two minutes, FirstFault names the cart service as the root cause, because its Redis port was changed from 6379 to 6380."
            className="h-auto w-full rounded-2xl border border-slate-900/10 bg-[#171b22] shadow-xl shadow-slate-900/10"
          >
            <source src={recording} type="video/mp4" />
          </video>
          <figcaption className="mt-3 text-sm text-slate-500">
            The answer, after two minutes. Play it to see the whole run, sped up to 37 seconds.
          </figcaption>
        </figure>
      </div>
    </section>
  )
}
