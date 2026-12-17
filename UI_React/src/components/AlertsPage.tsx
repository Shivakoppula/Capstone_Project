import { useEffect, useState } from 'react'
import { getAlerts, type Alert } from '../api/netpulse'
import { Icon } from './Icon'

export function AlertsPage() {
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    getAlerts()
      .then((response) => {
        if (active) setAlerts(response)
      })
      .catch((cause: unknown) => {
        if (active) {
          setError(cause instanceof Error ? cause.message : 'Could not load alerts.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <section className="content" aria-label="Alert history">
      <section className="panel">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">Monitoring</p>
            <h2>Device alerts</h2>
            <p className="section-description">Recorded status transitions across your network</p>
          </div>
          <span className="count-pill">{alerts.length} total</span>
        </div>
        {error && (
          <div className="inline-error" role="alert">
            {error}
          </div>
        )}
        {loading ? (
          <p className="empty-state">Loading alerts…</p>
        ) : alerts.length === 0 ? (
          <p className="empty-state">No alerts recorded.</p>
        ) : (
          <div className="alert-list">
            {alerts.map((alert, index) => (
              <article className="alert-item" key={`${alert.device_id}-${alert.timestamp}-${index}`}>
                <span className="alert-icon"><Icon name="warning" /></span>
                <div>
                  <p>{alert.message}</p>
                  <span className="table-subtext">
                    {alert.device_id} · {new Date(alert.timestamp).toLocaleString()}
                  </span>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </section>
  )
}
