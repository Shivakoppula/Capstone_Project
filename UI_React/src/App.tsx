import { useEffect, useRef, useState } from 'react'
import { createDevice, getDevices, type Device, type NewDevice } from './api/netpulse'
import { getSession, signOut, type SessionUser } from './api/auth'
import { AuthenticationError } from './api/client'
import { AlertsPage } from './components/AlertsPage'
import { DeviceForm } from './components/DeviceForm'
import { DevicesPage } from './components/DevicesPage'
import { HealthBadge } from './components/HealthBadge'
import { Icon } from './components/Icon'
import { ProfileMenu } from './components/ProfileMenu'
import { SignInPage } from './components/SignInPage'
import './App.css'

type Section = 'overview' | 'devices' | 'alerts'

function Dashboard({ user, onSignOut }: { user: SessionUser; onSignOut: () => Promise<void> }) {
  const [section, setSection] = useState<Section>('overview')
  const [darkMode, setDarkMode] = useState(false)
  const [devices, setDevices] = useState<Device[]>([])
  const [devicesLoading, setDevicesLoading] = useState(true)
  const [devicesRefreshing, setDevicesRefreshing] = useState(false)
  const [devicesError, setDevicesError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [submitting, setSubmitting] = useState(false)
  const registrationDialog = useRef<HTMLDialogElement>(null)
  const page = section === 'alerts' ? 'alerts' : 'devices'
  const canManage = user.role === 'operator'

  useEffect(() => {
    let active = true
    getDevices()
      .then((currentDevices) => {
        if (active) {
          setDevices(currentDevices)
          setDevicesError('')
        }
      })
      .catch((cause: unknown) => {
        if (active) {
          setDevicesError(cause instanceof Error ? cause.message : 'Could not load devices.')
        }
      })
      .finally(() => {
        if (active) {
          setDevicesLoading(false)
          setDevicesRefreshing(false)
        }
      })
    return () => {
      active = false
    }
  }, [section, refreshKey])

  const offlineCount = devices.filter((device) => device.status === 'offline').length
  const countUnavailable = devicesLoading || Boolean(devicesError)
  const countText = (count: number) => countUnavailable ? '\u2014' : count

  async function handleCreate(device: NewDevice) {
    setSubmitting(true)
    try {
      await createDevice(device)
      setDevices(await getDevices())
      setDevicesError('')
      registrationDialog.current?.close()
    } finally {
      setSubmitting(false)
    }
  }

  function openRegistration() {
    registrationDialog.current?.showModal()
  }

  return (
    <div className="app-shell" data-theme={darkMode ? 'dark' : 'light'}>
      <aside className="sidebar">
        <a className="brand" href="#overview" onClick={(event) => {
          event.preventDefault()
          setSection('overview')
        }}>
          <span className="brand-mark" aria-hidden="true">N</span>
          <span className="brand-name">NetPulse</span>
        </a>
        <nav className="sidebar-nav" aria-label="Main navigation">
          <button className={`sidebar-link${section === 'overview' ? ' is-active' : ''}`} type="button" aria-label="View network overview" aria-current={section === 'overview' ? 'page' : undefined} onClick={() => setSection('overview')}>
            <Icon name="home" /><span className="sidebar-label">Network Operations</span>
          </button>
          <button className={`sidebar-link${section === 'devices' ? ' is-active' : ''}`} type="button" aria-label="View devices" aria-current={section === 'devices' ? 'page' : undefined} onClick={() => setSection('devices')}>
            <Icon name="monitor" /><span className="sidebar-label">Devices</span>
          </button>
          <button className={`sidebar-link${section === 'alerts' ? ' is-active' : ''}`} type="button" aria-label="View alerts" aria-describedby="offline-device-summary" aria-current={section === 'alerts' ? 'page' : undefined} onClick={() => setSection('alerts')}>
            <Icon name="bell" /><span className="sidebar-label">Alerts</span>
            {!countUnavailable && offlineCount > 0 && <span className="sidebar-count" aria-hidden="true">{offlineCount}</span>}
          </button>
        </nav>
        <div className="sidebar-bottom">
          <p className="sidebar-note">YOUR NETWORK.<br />ONE CLEAR VIEW.</p>
          <button className="theme-toggle" type="button" role="switch" aria-label="Dark mode" aria-checked={darkMode} onClick={() => setDarkMode((current) => !current)}>
            <Icon name={darkMode ? 'moon' : 'sun'} />
            <span className="sidebar-label">{darkMode ? 'Dark mode' : 'Light mode'}</span>
            <span className="theme-track" aria-hidden="true"><span /></span>
          </button>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <span className="workspace-title">Network Operations Center</span>
          <div className="topbar__right">
            <HealthBadge />
            <button className="icon-button notification-button" type="button" aria-label="View alert notifications" aria-describedby="offline-device-summary" onClick={() => setSection('alerts')}>
              <Icon name="bell" />
              {!countUnavailable && offlineCount > 0 && <span className="notification-dot" aria-hidden="true" />}
            </button>
            <ProfileMenu user={user} onSignOut={onSignOut} />
          </div>
        </header>

        <main className="dashboard-main">
          <section className="hero">
            <div className="hero-content">
              <p className="eyebrow">Network operations center</p>
              <h1>Device Monitoring</h1>
              <p className="hero-copy">Keep your infrastructure in view. Register devices, track status, and respond to outages from one place.</p>
              <button className="button button--primary hero-register" type="button" disabled={!canManage} aria-label="Open device registration" aria-haspopup="dialog" aria-controls="device-registration" onClick={openRegistration}>
                <Icon name="plus" /> Register a Device
              </button>
            </div>
            <div className="network-visual" aria-hidden="true">
              <svg className="network-connections" viewBox="0 0 300 180" fill="none"><path d="M150 40v90M150 40C90 40 65 90 55 140m95-100c60 0 85 50 95 100M55 140h190" /></svg>
              <span className="network-node network-node--wifi"><Icon name="wifi" /></span>
              <span className="network-node network-node--router"><Icon name="router" /></span>
              <span className="network-node network-node--monitor"><Icon name="monitor" /></span>
              <span className="network-node network-node--server"><Icon name="server" /></span>
            </div>
          </section>

          <section className="summary-grid" aria-label="Network summary">
            <article className="summary-card summary-card--total">
              <span className="summary-icon"><Icon name="monitor" /></span>
              <div><h2>Total Devices</h2><strong>{countText(devices.length)}</strong></div>
            </article>
            <article className="summary-card summary-card--online">
              <span className="summary-icon"><Icon name="check" /></span>
              <div><h2>Online</h2><strong>{countText(devices.length - offlineCount)}</strong></div>
            </article>
            <article className="summary-card summary-card--offline">
              <span className="summary-icon"><Icon name="warning" /></span>
              <div><h2>Offline</h2><strong>{countText(offlineCount)}</strong></div>
            </article>
            <article className="summary-card summary-card--alerts">
              <span className="summary-icon"><Icon name="bell" /></span>
              <div><h2>Active Alerts</h2><strong>{countText(offlineCount)}</strong></div>
            </article>
          </section>

          <nav className="page-nav" aria-label="Dashboard sections">
            <button className={`page-nav__item${page === 'devices' ? ' is-active' : ''}`} type="button" aria-current={page === 'devices' ? 'page' : undefined} onClick={() => setSection('devices')}>Devices</button>
            <button className={`page-nav__item${page === 'alerts' ? ' is-active' : ''}`} type="button" aria-label="Alerts" aria-describedby="offline-device-summary" aria-current={page === 'alerts' ? 'page' : undefined} onClick={() => setSection('alerts')}>
              <span className="alerts-label">
                <span>Alerts</span>
                {!countUnavailable && offlineCount > 0 && <sup className="alert-count" aria-hidden="true">{offlineCount}</sup>}
              </span>
            </button>
          </nav>
          <span className="sr-only" id="offline-device-summary" aria-live="polite">
            {devicesLoading ? 'Loading offline device count' : devicesError ? 'Offline device count unavailable' : `${offlineCount} offline ${offlineCount === 1 ? 'device' : 'devices'}`}
          </span>

          {page === 'devices' ? (
            <DevicesPage
              canManage={canManage}
              devices={devices}
              loading={devicesLoading}
              loadError={devicesError}
              refreshing={devicesRefreshing}
              onRegister={openRegistration}
              onRefresh={() => {
                setDevicesRefreshing(true)
                setRefreshKey((current) => current + 1)
              }}
              onDevicesChange={(updatedDevices) => {
                setDevices(updatedDevices)
                setDevicesError('')
              }}
            />
          ) : (
            <>
              {devicesError && <div className="inline-error" role="alert">{devicesError}</div>}
              <AlertsPage />
            </>
          )}
          <footer className="footer"><span>NetPulse / Network visibility</span><span>Status updates at your fingertips</span></footer>
        </main>
      </div>

      <dialog ref={registrationDialog} id="device-registration" className="registration-dialog" aria-labelledby="registration-heading" onCancel={(event) => { if (submitting) event.preventDefault() }}>
        <div className="panel-heading registration-heading">
          <div><p className="eyebrow">Expand your inventory</p><h2 id="registration-heading">Register a device</h2></div>
          <button className="button" type="button" disabled={submitting} onClick={() => registrationDialog.current?.close()}>Close</button>
        </div>
        <DeviceForm submitting={submitting} onCreate={handleCreate} />
      </dialog>
    </div>
  )
}

function App() {
  const [user, setUser] = useState<SessionUser | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    const expireSession = () => setUser(null)
    window.addEventListener('netpulse-session-expired', expireSession)
    getSession().then((session) => {
      if (active) setUser(session)
    }).catch((cause: unknown) => {
      if (active && !(cause instanceof AuthenticationError)) {
        setError(cause instanceof Error ? cause.message : 'Could not check your session.')
      }
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => {
      active = false
      window.removeEventListener('netpulse-session-expired', expireSession)
    }
  }, [])

  if (loading) return <main className="app-shell sign-in-shell"><p role="status">Checking your session...</p></main>
  if (!user) return <SignInPage onSignIn={(session) => { setError(''); setUser(session) }} initialError={error} />

  return <Dashboard user={user} onSignOut={async () => {
    await signOut()
    setUser(null)
  }} />
}

export default App
