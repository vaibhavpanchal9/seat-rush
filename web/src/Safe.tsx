import { Component, type ReactNode } from 'react'

type Props = { children: ReactNode; again: () => void }

// If drawing fails, React takes the whole page away. Then this stands there instead of nothing. The
// login and the hold lie in sessionStorage, so they come back. React has this only for classes.
export class Safe extends Component<Props, { failed: boolean }> {
  override state = { failed: false }

  static getDerivedStateFromError = () => ({ failed: true })

  override render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="message" role="alert">
        <p>
          This page made a mistake and cannot go on.{' '}
          <button onClick={this.props.again}>Load the page again</button>
        </p>
      </main>
    )
  }
}
