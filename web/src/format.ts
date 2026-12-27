export const percent = (value: number): string => `${Math.round(value * 100)}%`

/** A difference in percentage points, with its sign. */
export const signed = (value: number): string =>
  `${value >= 0 ? '+' : '−'}${Math.abs(Math.round(value * 100))}`

export const clock = (time: string): string => time.slice(11, 19)

/** Split namespace/Kind/name, so that the name can stand out. */
export function parts(entity: string): { namespace: string; kind: string; name: string } {
  const [namespace = '', kind = '', ...name] = entity.split('/')
  return { namespace, kind, name: name.join('/') }
}

/** A short name. Only deployments go without their kind, because they are the usual case. */
export function label(entity: string): string {
  const { kind, name } = parts(entity)
  return kind === 'Deployment' ? name : `${kind} ${name}`
}

export function duration(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  return minutes ? `${minutes} min ${Math.round(seconds % 60)} s` : `${Math.round(seconds)} s`
}
