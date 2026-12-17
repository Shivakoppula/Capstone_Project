import { useRef, useState, type FormEvent } from 'react'
import { signIn, type SessionUser } from '../api/auth'

export function SignInPage({ onSignIn, initialError }: { onSignIn: (user: SessionUser) => void; initialError: string }) {
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const passwordInput = useRef<HTMLInputElement>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    setError('')
    setSubmitting(true)
    try {
      const user = await signIn(String(data.get('username')).trim(), String(data.get('password')))
      form.reset()
      onSignIn(user)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not sign in.')
      if (passwordInput.current) passwordInput.current.value = ''
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="app-shell sign-in-shell">
      <section className="sign-in-card" aria-labelledby="sign-in-heading">
        <span className="brand-mark" aria-hidden="true">N</span>
        <p className="eyebrow">Cisco</p>
        <h1 id="sign-in-heading">Sign in</h1>
        {/* <p className="section-description">Use an account created by your administrator.</p> */}
        <form className="member-form" onSubmit={(event) => void handleSubmit(event)}>
          <div className="form-grid">
            <label>Username<input name="username" autoComplete="username" maxLength={64} required disabled={submitting} /></label>
            <label>Password<input ref={passwordInput} name="password" type="password" autoComplete="current-password" maxLength={128} required disabled={submitting} /></label>
          </div>
          {(error || initialError) && <p className="form-error" role="alert">{error || initialError}</p>}
          <button className="button button--primary" type="submit" disabled={submitting}>{submitting ? 'Signing in...' : 'Sign in'}</button>
        </form>
      </section>
    </main>
  )
}
