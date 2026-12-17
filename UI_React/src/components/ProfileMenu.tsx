import { useRef, useState, type FormEvent } from 'react'
import { Icon } from './Icon'
import type { SessionUser } from '../api/auth'

interface TeamMember {
  id: number
  name: string
  email: string
  role: string
}

export function ProfileMenu({ user, onSignOut }: { user: SessionUser; onSignOut: () => Promise<void> }) {
  const [teamMembers, setTeamMembers] = useState<TeamMember[]>([])
  const [formError, setFormError] = useState('')
  const memberDialog = useRef<HTMLDialogElement>(null)
  const nextMemberId = useRef(0)
  const [signOutError, setSignOutError] = useState('')
  const [signingOut, setSigningOut] = useState(false)

  async function handleSignOut() {
    setSignOutError('')
    setSigningOut(true)
    try {
      await onSignOut()
    } catch (cause) {
      setSignOutError(cause instanceof Error ? cause.message : 'Could not sign out.')
    } finally {
      setSigningOut(false)
    }
  }

  function handleAddMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError('')
    const form = event.currentTarget
    const data = new FormData(form)
    const name = String(data.get('name')).trim()
    const email = String(data.get('email')).trim()
    const role = String(data.get('role')).trim()
    if (!name || !email || !role) {
      setFormError('Name, email, and role cannot be blank.')
      return
    }

    const member = { id: nextMemberId.current++, name, email, role }
    setTeamMembers((current) => [...current, member])
    form.reset()
    memberDialog.current?.close()
  }

  return (
    <>
      <button
        className="workspace-avatar"
        type="button"
        aria-label="Open profile"
        aria-haspopup="dialog"
        popoverTarget="profile-popover"
      >
        SK
      </button>
      <div id="profile-popover" className="profile-popover" popover="auto" role="dialog" aria-labelledby="profile-heading">
        <div className="profile-heading">
          <span className="profile-initials" aria-hidden="true">SK</span>
          <div><h2 id="profile-heading">CISCO</h2><p>NetPulse workspace</p></div>
          <button className="icon-button" type="button" aria-label="Close profile" popoverTarget="profile-popover" popoverTargetAction="hide">
            <Icon name="close" />
          </button>
        </div>
        <dl className="profile-details">
          <div><dt>Name:</dt><dd>Shiva Koppula</dd></div>
          <div><dt>Email:</dt><dd><a href="mailto:shkoppul@cisco.com">shkoppul@cisco.com</a></dd></div>
          <div><dt>Role:</dt><dd>Team Leader</dd></div>
          <div><dt>Batch:</dt><dd>05</dd></div>
        </dl>
        <nav className="profile-links" aria-label="Social profiles">
          <a href="https://github.com/Shivakoppula" target="_blank" rel="noopener noreferrer">
            GitHub <Icon name="external" /><span className="sr-only"> (opens in a new tab)</span>
          </a>
          <a href="https://www.linkedin.com/in/shiva-koppula" target="_blank" rel="noopener noreferrer">
            LinkedIn <Icon name="external" /><span className="sr-only"> (opens in a new tab)</span>
          </a>
        </nav>
        <details className="team-dropdown">
          <summary>
            <Icon name="users" />
            <span>Team</span>
            <span className="team-count" aria-live="polite" aria-atomic="true" aria-label={`${teamMembers.length} team ${teamMembers.length === 1 ? 'member' : 'members'}`}>{teamMembers.length}</span>
            <Icon name="down" className="team-chevron" />
          </summary>
          <button className="button team-add-button" type="button" aria-haspopup="dialog" aria-controls="add-team-member" onClick={() => {
            setFormError('')
            memberDialog.current?.showModal()
          }}>
            <Icon name="plus" /> Add Member
          </button>
          {teamMembers.length === 0 ? (
            <p className="team-empty">No team members yet.</p>
          ) : (
            <ul className="team-list">
              {teamMembers.map((member) => (
                <li key={member.id}>
                  <div className="team-member-details">
                    <strong>{member.name}</strong>
                    <span>{member.email}</span>
                    <span>{member.role}</span>
                  </div>
                  <button className="button button--small" type="button" aria-label={`Remove ${member.name}`} onClick={() => setTeamMembers((current) => current.filter((entry) => entry.id !== member.id))}>Remove</button>
                </li>
              ))}
            </ul>
          )}
          {/* <p className="team-note">Members are kept until this page is refreshed.</p> */}
        </details>
        <p className="profile-session">Signed in as {user.username} ({user.role})</p>
        {signOutError && <p className="form-error" role="alert">{signOutError}</p>}
        <button className="button profile-sign-out" type="button" disabled={signingOut} onClick={() => void handleSignOut()}>{signingOut ? 'Signing out...' : 'Sign out'}</button>
        <dialog ref={memberDialog} id="add-team-member" className="registration-dialog member-dialog" aria-labelledby="add-member-heading">
          <div className="panel-heading registration-heading">
            <h2 id="add-member-heading">Add Team Member</h2>
            <button className="button" type="button" onClick={() => memberDialog.current?.close()}>Close</button>
          </div>
          <form className="member-form" onSubmit={handleAddMember}>
            <p className="form-hint"><span className="required-marker" aria-hidden="true">*</span> Required fields</p>
            <div className="form-grid">
              <label>
                <span>Name <span className="required-marker" aria-hidden="true">*</span></span>
                <input name="name" autoComplete="name" maxLength={255} required />
              </label>
              <label>
                <span>Email <span className="required-marker" aria-hidden="true">*</span></span>
                <input name="email" type="email" autoComplete="email" maxLength={254} required />
              </label>
              <label>
                <span>Role <span className="required-marker" aria-hidden="true">*</span></span>
                <input name="role" maxLength={100} required />
              </label>
            </div>
            {formError && <p className="form-error" role="alert">{formError}</p>}
            <button className="button button--primary" type="submit">Add</button>
          </form>
        </dialog>
      </div>
    </>
  )
}
