import demo from '../assets/live.gif'

export function LiveCluster() {
  return (
    <section id="live" className="mx-auto max-w-6xl px-4 py-14">
      <h2 className="text-3xl font-bold text-slate-900">On your own cluster</h2>
      <div className="mt-6 grid gap-8 lg:grid-cols-5">
        <div className="space-y-3 lg:col-span-2">
          <p>
            One command investigates a running cluster. It only reads, with <code>kubectl</code>,
            and changes nothing.
          </p>
          <p>
            In the recording, someone has mistyped one port in the settings of Google's demo shop,
            so the cart service can't reach its database. The home page answers with error 500.
          </p>
          <p>
            Kubernetes only shows how things are now. FirstFault rebuilds what was edited from old
            replica sets, events and edit records, and puts it on one timeline with the logs.
          </p>
          <a
            className="inline-block underline underline-offset-4"
            href="https://github.com/AdrianTrill/FirstFault#use-it-on-your-own-cluster"
          >
            How to use it
          </a>
        </div>
        <img
          src={demo}
          alt="A terminal: the shop answers with error 500, and after two minutes FirstFault names the cart service as the root cause, because its Redis port was changed from 6379 to 6380."
          className="w-full rounded-xl border border-slate-200 lg:col-span-3"
        />
      </div>
    </section>
  )
}
