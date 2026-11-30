import { useEffect, useState } from 'react'
import { getHealth } from '../api/netpulse'

type HealthState =
  | { status: 'checking' }
  | { status: 'online' }
  | { status: 'offline'; message: string }

export function HealthBadge() {
  const [health, setHealth] = useState<HealthState>({ status: 'checking' })

  useEffect(() => {
    let active = true
    getHealth()
      .then((response) => {
        if (active) {
          setHealth(
            response.status === 'ok'
              ? { status: 'online' }
              : { status: 'offline', message: 'Unexpected health response' },
          )
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setHealth({
            status: 'offline',
            message: error instanceof Error ? error.message : 'Unable to reach API',
          })
        }
      })

    return () => {
      active = false
    }
  }, [])

  const label =
    health.status === 'checking'
      ? 'Checking API…'
      : health.status === 'online'
        ? 'API connected'
        : 'API unavailable'

  return (
    <span
      className={`health-badge health-badge--${health.status}`}
      title={health.status === 'offline' ? health.message : undefined}
      role="status"
    >
      <span className="health-badge__dot" aria-hidden="true" />
      {label}
    </span>
  )
}
