import { useState } from 'react'
import { AlertsPage } from './components/AlertsPage'
import { DevicesPage } from './components/DevicesPage'
import { HealthBadge } from './components/HealthBadge'
import './App.css'

type Page = 'devices' | 'alerts'

function App() {
  const [page, setPage] = useState<Page>('devices')

  return (
    <div className="app-shell">
      <header className="topbar">
        <a
          className="brand"
          href="#devices"
          onClick={(event) => {
            event.preventDefault()
            setPage('devices')
          }}
        >
          <span className="brand-mark" aria-hidden="true">N</span>
          <span>NetPulse</span>
        </a>
        <div className="topbar__right">
          <span className="environment-label">NETWORK OPERATIONS</span>
          <HealthBadge />
        </div>
      </header>

      <section className="hero">
        <div>
          <p className="eyebrow">Network operations center</p>
          <h1>Device monitoring</h1>
          <p className="hero-copy">
            Keep your infrastructure in view. Register devices, track status, and
            respond to outages from one place.
          </p>
        </div>
        <div className="hero-art" aria-hidden="true">
          <span className="hero-art__ring hero-art__ring--outer" />
          <span className="hero-art__ring hero-art__ring--inner" />
          <span className="hero-art__core" />
          <span className="hero-art__signal hero-art__signal--one" />
          <span className="hero-art__signal hero-art__signal--two" />
        </div>
      </section>

      <nav className="page-nav" aria-label="Dashboard sections">
        <button
          className={page === 'devices' ? 'page-nav__item is-active' : 'page-nav__item'}
          type="button"
          aria-current={page === 'devices' ? 'page' : undefined}
          onClick={() => setPage('devices')}
        >
          Devices
        </button>
        <button
          className={page === 'alerts' ? 'page-nav__item is-active' : 'page-nav__item'}
          type="button"
          aria-current={page === 'alerts' ? 'page' : undefined}
          onClick={() => setPage('alerts')}
        >
          Alerts
        </button>
      </nav>

      {page === 'devices' ? <DevicesPage /> : <AlertsPage />}

      <footer className="footer">
        <span>NETPULSE · NETWORK VISIBILITY</span>
        <span>API status is checked live</span>
      </footer>
    </div>
  )
}

export default App
