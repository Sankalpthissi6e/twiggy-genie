import { useEffect, useRef, useState } from 'react'
import { saveProfile } from './api.js'
import ProfileFields, { forServer } from './ProfileFields.jsx'

export default function ProfileDialog({ profile, onSaved, onClose, onLogout }) {
  const dialog = useRef(null)
  const [value, setValue] = useState({ ...profile, budget: profile.budget ?? '' })
  const [problem, setProblem] = useState('')

  useEffect(() => { dialog.current.showModal() }, [])

  async function save(event) {
    event.preventDefault()
    const { diet, allergens, city, budget, address } = value
    // If only the city changes, the old address is wrong, so the server picks the city centre.
    const moved = city !== profile.city && address === profile.address
    try {
      onSaved(await saveProfile(forServer({
        diet, allergens, city, budget, address: moved ? '' : address })))
    } catch (error) {
      setProblem(error.message)
    }
  }

  return (
    <dialog ref={dialog} onClose={onClose} className="paper">
      <form onSubmit={save}>
        <h2>Your food profile</h2>
        <p className="small">{profile.email || 'Test user'}</p>
        <ProfileFields value={value} onChange={setValue} />
        {problem && <p className="problem" role="alert">{problem}</p>}
        <div className="actions">
          <button className="dark">Save profile</button>
          <button type="button" className="link" onClick={onClose}>Close</button>
          <button type="button" className="link" onClick={onLogout}>Log out</button>
        </div>
      </form>
    </dialog>
  )
}
