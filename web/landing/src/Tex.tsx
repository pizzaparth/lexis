import html from './data/tex.json'

/** A formula rendered at build time by scripts/tex.mjs. */
export function Tex({ id }: { id: string }) {
  const markup = (html as Record<string, string>)[id]
  if (markup === undefined) throw new Error(`no formula named ${id}`)
  return <span className="tex" dangerouslySetInnerHTML={{ __html: markup }} />
}
