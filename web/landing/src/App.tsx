import { Doubt } from './Doubt'
import { Hero } from './Hero'
import { How } from './How'
import { Law } from './Law'
import { Logo } from './Logo'
import { Results } from './Results'
import { useSmoothScroll } from './scroll'
import { Start } from './Start'
import { Systems } from './Systems'
import { Units } from './Units'

export function App() {
  useSmoothScroll()
  return (
    <>
      <Hero />
      <main>
        <Law />
        <How />
        <Doubt />
        <Units />
        <Systems />
        <Results />
        <Start />
      </main>
      <footer>
        <p className="brand">
          <Logo />
          Lexis
        </p>
        <p>
          Lexis finds candidates, not proofs. It does not handle partial differential equations, and searches
          get harder as you add variables.
        </p>
        <p>
          MIT licence. Planet data from Kepler (1618), NASA, and JPL. JPL computes the years of comets and dwarf
          planets from their measured orbits. Pelt data from the Hudson’s Bay Company.
        </p>
      </footer>
    </>
  )
}
