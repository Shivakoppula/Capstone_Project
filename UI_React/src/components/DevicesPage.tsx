import { useState, type Dispatch, type SetStateAction } from 'react'
import { updateDeviceStatus, type Device, type DeviceStatus } from '../api/netpulse'
import { Icon } from './Icon'

interface DevicesPageProps {
  canManage: boolean
  devices: Device[]
  loading: boolean
  loadError: string
  refreshing: boolean
  onRegister: () => void
  onRefresh: () => void
  onDevicesChange: Dispatch<SetStateAction<Device[]>>
}

type SortKey = 'name' | 'ip_address' | 'location'

export function DevicesPage({ canManage, devices, loading, loadError, refreshing, onRegister, onRefresh, onDevicesChange }: DevicesPageProps) {
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [pageSize, setPageSize] = useState(10)
  const [page, setPage] = useState(1)
  const [sortKey, setSortKey] = useState<SortKey>('name')
  const [sortAscending, setSortAscending] = useState(true)
  const term = search.trim().toLowerCase()
  const filteredDevices = devices
    .filter((device) =>
      [device.name, device.device_id, device.ip_address, device.location, device.device_type]
        .some((value) => value?.toLowerCase().includes(term)),
    )
    .sort((first, second) =>
      (first[sortKey] || '').localeCompare(second[sortKey] || '', undefined, { numeric: true }) * (sortAscending ? 1 : -1),
    )
  const pageCount = Math.max(1, Math.ceil(filteredDevices.length / pageSize))
  const currentPage = Math.min(page, pageCount)
  const start = (currentPage - 1) * pageSize
  const visibleDevices = filteredDevices.slice(start, start + pageSize)

  function sortBy(key: SortKey) {
    setSortAscending(key === sortKey ? !sortAscending : true)
    setSortKey(key)
    setPage(1)
  }

  async function handleStatusChange(deviceId: string, status: DeviceStatus) {
    setError('')
    try {
      const updated = await updateDeviceStatus(deviceId, status)
      onDevicesChange((current) =>
        current.map((device) => device.device_id === updated.device_id ? updated : device),
      )
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not update device status.')
    }
  }

  return (
    <section className="content" aria-label="Device inventory">
      <div className="panel device-panel">
        <div className="panel-heading inventory-heading">
          <div>
            <h2>Devices</h2>
            <p className="section-description">View and manage your registered devices</p>
          </div>
          <div className="device-toolbar">
            <label className="search-field">
              <Icon name="search" />
              <span className="sr-only">Search devices</span>
              <input type="search" placeholder="Search by device, IP or location" value={search} onChange={(event) => {
                setSearch(event.target.value)
                setPage(1)
              }} />
            </label>
            <button className="icon-button refresh-button" type="button" aria-label="Refresh devices" disabled={refreshing || loading} onClick={() => {
              setError('')
              onRefresh()
            }}>
              <Icon name="refresh" className={refreshing ? 'is-spinning' : ''} />
            </button>
            <button className="button button--primary registration-trigger" type="button" disabled={!canManage} aria-haspopup="dialog" aria-controls="device-registration" onClick={onRegister}>
              <Icon name="plus" /> Register device
            </button>
          </div>
        </div>
        {(error || loadError) && <div className="inline-error" role="alert">{error || loadError}</div>}
        {loading ? (
          <p className="empty-state">Loading devices…</p>
        ) : devices.length === 0 && !error && !loadError ? (
          <div className="empty-state"><Icon name="monitor" /><p>No devices registered yet. Choose Register device to get started.</p></div>
        ) : devices.length === 0 ? null : filteredDevices.length === 0 ? (
          <p className="empty-state">No devices match your search.</p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col" aria-sort={sortKey === 'name' ? sortAscending ? 'ascending' : 'descending' : 'none'}>
                    <button className="sort-button" type="button" aria-label="Sort by device name" onClick={() => sortBy('name')}>Device <Icon name="sort" /></button>
                  </th>
                  <th scope="col">Type</th>
                  <th scope="col" aria-sort={sortKey === 'ip_address' ? sortAscending ? 'ascending' : 'descending' : 'none'}>
                    <button className="sort-button" type="button" aria-label="Sort by IP address" onClick={() => sortBy('ip_address')}>IP Address <Icon name="sort" /></button>
                  </th>
                  <th scope="col" aria-sort={sortKey === 'location' ? sortAscending ? 'ascending' : 'descending' : 'none'}>
                    <button className="sort-button" type="button" aria-label="Sort by location" onClick={() => sortBy('location')}>Location <Icon name="sort" /></button>
                  </th>
                  <th scope="col">Status</th>
                  <th scope="col" className="table-action">Actions</th>
                </tr>
              </thead>
              <tbody>
                {visibleDevices.map((device) => (
                  <tr key={device.device_id}>
                    <td data-label="Device">
                      <strong>{device.name}</strong>
                      <span className="table-subtext">{device.device_id}</span>
                    </td>
                    <td data-label="Type"><span className="cell-with-icon capitalize"><Icon name={device.device_type} />{device.device_type}</span></td>
                    <td data-label="IP address" className="mono">{device.ip_address}</td>
                    <td data-label="Location"><span className="cell-with-icon"><Icon name="pin" />{device.location || 'Not specified'}</span></td>
                    <td data-label="Status"><span className={`status-pill status-pill--${device.status}`}>{device.status}</span></td>
                    <td className="table-action">
                      <button className="button button--small" type="button" disabled={!canManage} onClick={() => void handleStatusChange(device.device_id, device.status === 'online' ? 'offline' : 'online')}>
                        Set {device.status === 'online' ? 'offline' : 'online'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!loading && !loadError && (
          <div className="table-footer">
            <p>Showing {filteredDevices.length === 0 ? '0' : `${start + 1}-${Math.min(start + pageSize, filteredDevices.length)}`} of {filteredDevices.length} {filteredDevices.length === 1 ? 'device' : 'devices'}</p>
            <div className="pagination">
              <label>Rows per page
                <select value={pageSize} onChange={(event) => { setPageSize(Number(event.target.value)); setPage(1) }}>
                  <option value={5}>5</option><option value={10}>10</option><option value={25}>25</option>
                </select>
              </label>
              <button className="icon-button" type="button" aria-label="Previous page" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}><Icon name="left" /></button>
              <span className="current-page" aria-label={`Page ${currentPage} of ${pageCount}`}>{currentPage}</span>
              <button className="icon-button" type="button" aria-label="Next page" disabled={currentPage === pageCount} onClick={() => setPage(currentPage + 1)}><Icon name="right" /></button>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
