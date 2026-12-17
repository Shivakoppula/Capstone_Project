import { useState, type FormEvent } from 'react'
import type { DeviceType, NewDevice } from '../api/netpulse'

interface DeviceFormProps {
  submitting: boolean
  onCreate: (device: NewDevice) => Promise<void>
}

const ipv4Pattern =
  /^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$/

export function DeviceForm({ submitting, onCreate }: DeviceFormProps) {
  const [formError, setFormError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError('')
    const form = event.currentTarget
    const data = new FormData(form)
    const deviceId = String(data.get('device_id')).trim()
    const name = String(data.get('name')).trim()
    const ipAddress = String(data.get('ip_address')).trim()
    if (!deviceId || !name) {
      setFormError('Device ID and device name cannot be blank.')
      return
    }
    if (!ipv4Pattern.test(ipAddress)) {
      setFormError('Enter a valid IPv4 address.')
      return
    }

    const device: NewDevice = {
      device_id: deviceId,
      name,
      device_type: String(data.get('device_type')) as DeviceType,
      ip_address: ipAddress,
      status: 'online',
      location: String(data.get('location')).trim() || null,
    }

    try {
      await onCreate(device)
      form.reset()
    } catch (error) {
      setFormError(error instanceof Error ? error.message : 'Could not register device.')
    }
  }

  return (
    <form className="device-form" onSubmit={handleSubmit}>
      <p className="form-hint"><span className="required-marker" aria-hidden="true">*</span> Required fields</p>
      <div className="form-grid">
        <label>
          <span>Device ID <span className="required-marker" aria-hidden="true">*</span></span>
          <input name="device_id" maxLength={64} placeholder="RTR-101" required />
        </label>
        <label>
          <span>Device name <span className="required-marker" aria-hidden="true">*</span></span>
          <input name="name" maxLength={255} placeholder="Branch Router" required />
        </label>
        <label>
          <span>Type <span className="required-marker" aria-hidden="true">*</span></span>
          <select name="device_type" defaultValue="router" required>
            <option value="router">Router</option>
            <option value="switch">Switch</option>
            <option value="server">Server</option>
          </select>
        </label>
        <label>
          <span>IPv4 address <span className="required-marker" aria-hidden="true">*</span></span>
          <input
            name="ip_address"
            inputMode="decimal"
            placeholder="192.168.10.1"
            required
          />
        </label>
        <label className="form-grid__wide">
          <span>Location <span className="muted">(optional)</span></span>
          <input name="location" maxLength={255} placeholder="Building A" />
        </label>
      </div>
      {formError && (
        <p className="form-error" role="alert">
          {formError}
        </p>
      )}
      <button className="button button--primary" type="submit" disabled={submitting}>
        {submitting ? 'Registering…' : 'Register device'}
      </button>
    </form>
  )
}
