import { COMMAND } from './Install'

export function Start() {
  return (
    <section className="start" id="start">
      <div className="start-text">
        <h2>Try it on Kepler’s planets</h2>
        <p>You need Python 3.12 or newer. Nothing leaves your computer.</p>
        <pre tabIndex={0} aria-label="Commands">
          <code>
            {COMMAND}
            {'\n'}lexis examples
            {'\n'}lexis discover examples/kepler_1618.toml
          </code>
        </pre>
        <p>Then point it at your own table, or open the workbench in your browser:</p>
        <pre tabIndex={0} aria-label="More commands">
          <code>
            lexis discover data.csv --target y
            {'\n'}lexis ui
          </code>
        </pre>
        <p>
          <a href="https://github.com/pizzaparth/lexis">Read the code and the design notes on GitHub</a>
        </p>
      </div>
      <div className="window">
        <img
          src="/workbench.webp"
          width="1360"
          height="980"
          loading="lazy"
          alt="The Lexis workbench showing an equation, its verdict, a chart of the fit, and a list of checks"
        />
      </div>
    </section>
  )
}
