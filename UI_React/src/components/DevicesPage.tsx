import { useCallback, useEffect, useState } from 'react'
import {
  createDevice,
  getDevices,
  updateDeviceStatus,
  type Device,
  type DeviceStatus,
  type NewDevice,
} from '../api/netpulse'
import { DeviceForm } from './DeviceForm'

export function DevicesPage() {
  const [devices, setDevices] = useState<Device[]>([])
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const refreshDevices = useCallback(async () => {
    try {
      const currentDevices = await getDevices()
      setError('')
      setDevices(currentDevices)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not load devices.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    getDevices()
      .then((currentDevices) => {
        if (active) setDevices(currentDevices)
      })
      .catch((cause: unknown) => {
        if (active) {
          setError(cause instanceof Error ? cause.message : 'Could not load devices.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  async function handleCreate(device: NewDevice) {
    setSubmitting(true)
    setError('')
    try {
      await createDevice(device)
      await refreshDevices()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not register device.')
      throw cause
    } finally {
      setSubmitting(false)
    }
  }

  async function handleStatusChange(deviceId: string, status: DeviceStatus) {
    setError('')
    try {
      const updated = await updateDeviceStatus(deviceId, status)
      setDevices((current) =>
        current.map((device) =>
          device.device_id === updated.device_id ? updated : device,
        ),
      )
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not update device status.')
    }
  }

  return (
    <main className="content">
      <section className="panel">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">Inventory</p>
            <h2>Register a device</h2>
          </div>
        </div>
        <DeviceForm submitting={submitting} onCreate={handleCreate} />
      </section>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">Live inventory</p>
            <h2>Devices</h2>
          </div>
          <span className="count-pill">{devices.length} total</span>
        </div>
        {error && (
          <div className="inline-error" role="alert">
            {error}
          </div>
        )}
        {loading ? (
          <p className="empty-state">Loading devices…</p>
        ) : devices.length === 0 && !error ? (
          <p className="empty-state">No devices registered yet. Add one above to get started.</p>
        ) : devices.length === 0 ? null : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Device</th>
                  <th>Type</th>
                  <th>IP address</th>
                  <th>Location</th>
                  <th>Status</th>
                  <th><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {devices.map((device) => (
                  <tr key={device.device_id}>
                    <td>
                      <strong>{device.name}</strong>
                      <span className="table-subtext">{device.device_id}</span>
                    </td>
                    <td className="capitalize">{device.device_type}</td>
                    <td className="mono">{device.ip_address}</td>
                    <td>{device.location || '—'}</td>
                    <td>
                      <span className={`status-pill status-pill--${device.status}`}>
                        {device.status}
                      </span>
                    </td>
                    <td className="table-action">
                      <button
                        className="button button--small"
                        type="button"
                        onClick={() =>
                          void handleStatusChange(
                            device.device_id,
                            device.status === 'online' ? 'offline' : 'online',
                          )
                        }
                      >
                        Set {device.status === 'online' ? 'offline' : 'online'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  )
}
