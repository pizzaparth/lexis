import { useEffect, useState } from 'react'

export const COMMAND = 'pip install git+https://github.com/pizzaparth/lexis'

export function Install() {
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 1800)
    return () => clearTimeout(timer)
  }, [copied])
  return (
    <div className="install">
      <code>{COMMAND}</code>
      <button type="button" onClick={() => void navigator.clipboard.writeText(COMMAND).then(() => setCopied(true))}>
        <span aria-live="polite">{copied ? 'Copied' : 'Copy'}</span>
      </button>
    </div>
  )
}
