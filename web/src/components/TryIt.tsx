import { REPOSITORY } from '../format.ts'
import answer from '../assets/live-answer.png'
import recording from '../assets/live.mp4'
import page from '../assets/page.png'
import { Command } from './Command.tsx'
import { Icon } from './Icon.tsx'

const RUN = `uvx --from git+${REPOSITORY} firstfault`
// Made by the demo itself, whenever the site is published.
const EXAMPLE = `${import.meta.env.BASE_URL}example.html`

const BUTTON =
  'inline-flex min-h-11 items-center gap-2 rounded-full bg-slate-900 px-5 text-sm font-semibold text-white transition-[background-color,scale] duration-150 hover:bg-slate-700 active:scale-97'

export function TryIt() {
  return (
    <section id="try" className="bg-slate-50 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl space-y-20 lg:space-y-28">
        <div className="grid items-center gap-x-16 gap-y-10 lg:grid-cols-[1fr_1.3fr]">
          <div className="min-w-0 space-y-5 text-pretty">
            <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
              Try it yourself
            </h2>
            <p className="text-lg">
              One command makes up the outage of a small shop, solves it, and opens the
              investigation in your browser. It needs{' '}
              <a href="https://docs.astral.sh/uv/" className="underline underline-offset-4">
                uv
              </a>
              , but no cluster and no model.
            </p>
            <Command>{`${RUN} demo`}</Command>
            <a href={EXAMPLE} className={BUTTON}>
              See the page it opens
              <Icon name="arrow" />
            </a>
          </div>
          <a
            href={EXAMPLE}
            className="block overflow-hidden rounded-2xl shadow-2xl shadow-slate-900/25 transition-[translate] duration-300 ease-settle hover:-translate-y-1"
          >
            <img
              src={page}
              width="1440"
              height="1010"
              loading="lazy"
              alt="The page of an investigation. It names payment as the root cause, shows that its BANK_URL was changed from port 8080 to 8081, suggests to change it back, and draws how the failure reached checkout and web."
              className="h-auto w-full"
            />
          </a>
        </div>

        <div className="grid items-start gap-x-16 gap-y-10 lg:grid-cols-[1fr_1.3fr]">
          <div className="min-w-0 space-y-5 text-pretty lg:sticky lg:top-16">
            <h3 className="text-2xl font-bold tracking-tight text-slate-900">
              On your own cluster
            </h3>
            <p className="text-lg">
              With a model behind an OpenAI-compatible API, it investigates a running cluster. It
              only reads, with <code>kubectl</code>, and changes nothing.
            </p>
            <Command>{`${RUN} investigate "checkout fails" --open`}</Command>
            <p>
              Kubernetes only shows how things are now. FirstFault rebuilds what was edited from old
              replica sets, events and edit records, and puts it on one timeline with the logs.
            </p>
            <a href={`${REPOSITORY}#use-it-on-your-own-cluster`} className={BUTTON}>
              How to set it up
              <Icon name="arrow" />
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
              A real cluster with Google’s demo shop, after someone mistyped one port. The answer
              came after two minutes. Play it to see the whole run, sped up to 37 seconds.
            </figcaption>
          </figure>
        </div>
      </div>
    </section>
  )
}
