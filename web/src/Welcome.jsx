import { useState } from 'react'
import { demoUser, login, signup } from './api.js'
import ProfileFields, { forServer } from './ProfileFields.jsx'

const NEW_PROFILE = { diet: 'veg', allergens: [], city: 'Bengaluru', budget: 500, address: '' }

export default function Welcome({ onToken }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [profile, setProfile] = useState(NEW_PROFILE)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')

  async function enter(getToken) {
    setBusy(true)
    setProblem('')
    try {
      onToken((await getToken()).token)
    } catch (error) {
      setProblem(error.message)
      setBusy(false)
    }
  }

  function submit(event) {
    event.preventDefault()
    enter(() => mode === 'login'
      ? login(email, password)
      : signup({ email, password, ...forServer(profile) }))
  }

  return (
    <main className="welcome">
      <section className="pitch">
        <img src="/leaf.svg" alt="" width="52" height="52" />
        <h1>Say what you feel like eating.</h1>
        <p>Genie finds it, skips anything unsafe for you, and orders only after your yes.</p>
        <button className="primary" disabled={busy} onClick={() => enter(demoUser)}>
          {busy ? 'Opening…' : 'Try it without an account'}
        </button>
        <p className="small">You get a vegetarian test user in Bengaluru with a peanut allergy.
          The first visit can take a minute while the server wakes up.</p>
      </section>

      <form className="paper" onSubmit={submit}>
        <h2>{mode === 'login' ? 'Log in' : 'Create your account'}</h2>
        <label>Email
          <input type="email" required value={email} autoComplete="email"
            onChange={(event) => setEmail(event.target.value)} />
        </label>
        <label>Password
          <input type="password" required minLength={mode === 'login' ? 1 : 8} value={password}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            onChange={(event) => setPassword(event.target.value)} />
        </label>
        {mode === 'signup' && <ProfileFields value={profile} onChange={setProfile} />}
        {problem && <p className="problem" role="alert">{problem}</p>}
        <button className="dark" disabled={busy}>
          {mode === 'login' ? 'Log in' : 'Create account'}
        </button>
        <button type="button" className="link"
          onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setProblem('') }}>
          {mode === 'login' ? 'New here? Create an account' : 'Have an account? Log in'}
        </button>
      </form>
    </main>
  )
}
