import { expect, test } from '@playwright/test'
import { spawn, execFileSync, type ChildProcess } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdtemp, rm } from 'node:fs/promises'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const uiDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const projectDir = path.resolve(uiDir, '..')
const pythonSetting = process.env.NETPULSE_TEST_PYTHON
const python = pythonSetting?.includes('/')
  ? path.resolve(uiDir, pythonSetting)
  : pythonSetting || 'python3'
let frontendUrl: string
let apiUrl: string
let dbPath: string
let tempDir: string
let api: ChildProcess | undefined
let vite: ChildProcess | undefined
const testUsername = 'browser-operator'
const testPassword = randomBytes(24).toString('base64url')

async function availablePort(): Promise<number> {
  const server = createServer()
  await new Promise<void>((resolve, reject) => {
    server.once('error', reject)
    server.listen(0, '127.0.0.1', resolve)
  })
  const address = server.address()
  if (!address || typeof address === 'string') throw new Error('Could not allocate API port')
  const port = address.port
  await new Promise<void>((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()))
  })
  return port
}

function startProcess(
  command: string,
  args: string[],
  env: NodeJS.ProcessEnv,
  cwd = projectDir,
): ChildProcess {
  const child = spawn(command, args, {
    cwd,
    env: { ...process.env, ...env },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  child.stdout?.on('data', (data: Buffer) => process.stdout.write(data))
  child.stderr?.on('data', (data: Buffer) => process.stderr.write(data))
  return child
}

async function waitForServer(url: string, child: ChildProcess): Promise<void> {
  let spawnError: Error | undefined
  child.once('error', (error) => { spawnError = error })
  const deadline = Date.now() + 15000
  while (Date.now() < deadline) {
    if (spawnError) throw spawnError
    if (child.exitCode !== null || child.signalCode !== null) {
      throw new Error(`Server exited before becoming ready: ${url}`)
    }
    try {
      const response = await fetch(url)
      if (response.ok) return
    } catch {
      // The server may not have bound its port yet.
    }
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
  throw new Error(`Server did not become ready: ${url}`)
}

async function stopProcess(child: ChildProcess | undefined): Promise<void> {
  if (!child || child.exitCode !== null || child.signalCode !== null) return
  await new Promise<void>((resolve, reject) => {
    const timer = setTimeout(() => {
      child.kill('SIGKILL')
      reject(new Error('Server did not stop within 5 seconds'))
    }, 5000)
    child.once('exit', () => {
      clearTimeout(timer)
      resolve()
    })
    child.kill('SIGTERM')
  })
}

function databaseEnv(): NodeJS.ProcessEnv {
  return {
    NETPULSE_REPOSITORY: 'mysql',
    DATABASE_URL: `sqlite+pysqlite:///${dbPath}`,
    PYTHON_DOTENV_DISABLED: '1',
    NETPULSE_ENV: 'development',
    NETPULSE_AUTH_DB: path.join(tempDir, 'auth.sqlite3'),
    NETPULSE_ALLOWED_ORIGINS: frontendUrl,
    NETPULSE_TEST_USERNAME: testUsername,
    NETPULSE_TEST_PASSWORD: testPassword,
  }
}

async function startApi(): Promise<ChildProcess> {
  const port = new URL(apiUrl).port
  const child = startProcess(python, [
    '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', port,
  ], databaseEnv())
  try {
    await waitForServer(`${apiUrl}/health`, child)
  } catch (error) {
    await stopProcess(child)
    throw error
  }
  return child
}

function readDatabase(): { devices: string[][]; alerts: string[][] } {
  const script = [
    'import json, sqlite3, sys',
    'db = sqlite3.connect(sys.argv[1])',
    "devices = db.execute('SELECT device_id, name, device_type, ip_address, status, location FROM devices ORDER BY device_id').fetchall()",
    "alerts = db.execute('SELECT device_id, message FROM alerts ORDER BY id').fetchall()",
    "print(json.dumps({'devices': devices, 'alerts': alerts}))",
  ].join('\n')
  return JSON.parse(execFileSync(python, ['-c', script, dbPath], { encoding: 'utf8' }))
}

test.describe.configure({ mode: 'serial' })

test.beforeAll(async () => {
  tempDir = await mkdtemp(path.join(tmpdir(), 'netpulse-e2e-'))
  dbPath = path.join(tempDir, 'netpulse.sqlite')
  apiUrl = `http://127.0.0.1:${await availablePort()}`
  const frontendPort = await availablePort()
  frontendUrl = `http://127.0.0.1:${frontendPort}`
  try {
    execFileSync(python, [
      '-c',
      [
        'import os',
        'from app.db.session import Base, engine',
        'import app.db.models',
        'from app.auth import AuthSettings, AuthStore',
        'Base.metadata.create_all(engine)',
        'store = AuthStore(AuthSettings.from_env())',
        'store.initialize()',
        'store.create_user(os.environ["NETPULSE_TEST_USERNAME"], os.environ["NETPULSE_TEST_PASSWORD"], "operator")',
        'store.create_user("browser-viewer", os.environ["NETPULSE_TEST_PASSWORD"], "viewer")',
      ].join('\n'),
    ], { cwd: projectDir, env: { ...process.env, ...databaseEnv() }, stdio: 'pipe' })
    api = await startApi()
    vite = startProcess(process.execPath, [
      path.join(uiDir, 'node_modules/vite/bin/vite.js'),
      '--host', '127.0.0.1', '--port', String(frontendPort), '--strictPort', '--bypass-lock',
    ], { API_PROXY_TARGET: apiUrl }, uiDir)
    await waitForServer(frontendUrl, vite)
  } catch (error) {
    await stopProcess(vite)
    await stopProcess(api)
    await rm(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
    throw error
  }
})

test.afterAll(async () => {
  try {
    await stopProcess(vite)
  } finally {
    try {
      await stopProcess(api)
    } finally {
      if (tempDir) {
        await rm(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
      }
    }
  }
})

test.beforeEach(async ({ page }) => {
  const response = await page.request.post(`${frontendUrl}/api/auth/login`, {
    headers: { Origin: frontendUrl },
    data: { username: testUsername, password: testPassword },
  })
  expect(response.status()).toBe(200)
})

test('uses an HttpOnly session without API keys or JavaScript-readable tokens', async ({ page }) => {
  const deviceRequest = page.waitForRequest((request) =>
    request.url() === `${frontendUrl}/api/devices` && request.method() === 'GET',
  )

  await page.goto(frontendUrl)
  await expect(page.getByRole('status')).toHaveText('API connected')
  const deviceRequestHeaders = await (await deviceRequest).allHeaders()
  expect(deviceRequestHeaders.cookie).toContain('netpulse_session=')
  const sessionCookie = (await page.context().cookies()).find((cookie) => cookie.name === 'netpulse_session')
  expect(sessionCookie?.httpOnly).toBe(true)
  expect(sessionCookie?.sameSite).toBe('Strict')
  expect(deviceRequestHeaders).not.toHaveProperty('authorization')
  expect(deviceRequestHeaders).not.toHaveProperty('x-api-key')
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([])
  expect(await page.evaluate('Object.keys(sessionStorage)')).toEqual([])
  expect(await page.evaluate('document.cookie')).not.toContain('netpulse_session')
})

test('rejects missing, blank, and invalid IPv4 input without writing to the database', async ({ page }) => {
  let submissions = 0
  page.on('request', (request) => {
    if (request.method() === 'POST' && request.url() === `${frontendUrl}/api/devices`) submissions++
  })
  await page.goto(frontendUrl)
  await expect(page.getByRole('status')).toHaveText('API connected')
  await expect(page.getByLabel('Device ID')).not.toBeVisible()
  await page.getByRole('button', { name: 'Register device', exact: true }).click()
  await expect(page.getByRole('dialog', { name: 'Register a device' })).toBeVisible()
  await page.getByRole('dialog').getByRole('button', { name: 'Register device' }).click()
  await expect(page.locator('input[name="device_id"]:invalid')).toHaveCount(1)

  await page.getByLabel('Device ID').fill('   ')
  await page.getByRole('dialog').getByLabel('Device name').fill('Router')
  await page.getByLabel('IPv4 address').fill('192.168.10.1')
  await page.getByRole('dialog').getByRole('button', { name: 'Register device' }).click()
  await expect(page.getByRole('alert')).toHaveText('Device ID and device name cannot be blank.')
  await page.getByLabel('Device ID').fill('INVALID-1')
  await page.getByRole('dialog').getByLabel('Device name').fill('   ')
  await page.getByRole('dialog').getByRole('button', { name: 'Register device' }).click()
  await expect(page.getByRole('alert')).toHaveText('Device ID and device name cannot be blank.')

  await page.getByRole('dialog').getByLabel('Device name').fill('Invalid IP')
  await expect(page.getByLabel('Device ID')).toHaveAttribute('maxlength', '64')
  await expect(page.getByRole('dialog').getByLabel('Device name')).toHaveAttribute('maxlength', '255')
  for (const address of ['999.168.1.1', '192.168.1', '2001:db8::1', '192.168.01.1']) {
    await page.getByLabel('IPv4 address').fill(address)
    await page.getByRole('dialog').getByRole('button', { name: 'Register device' }).click()
    await expect(page.getByRole('alert')).toHaveText('Enter a valid IPv4 address.')
  }
  expect(submissions).toBe(0)
  expect(readDatabase()).toEqual({ devices: [], alerts: [] })
})

test('shows a loading failure rather than an empty inventory', async ({ page }) => {
  await page.route(`${frontendUrl}/api/devices`, async (route) => {
    await route.abort()
  })
  await page.goto(frontendUrl)
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.getByText('No devices registered yet.')).toHaveCount(0)
  await expect(page.locator('.alert-count')).toHaveCount(0)
  expect(readDatabase()).toEqual({ devices: [], alerts: [] })
})

test('registers, updates, and persists the device and alert across an API restart', async ({ page }) => {
  await page.goto(frontendUrl)
  await page.getByRole('button', { name: 'Register device', exact: true }).click()
  await page.getByLabel('Device ID').fill('  RTR-101  ')
  await page.getByRole('dialog').getByLabel('Device name').fill('  Branch Router  ')
  await page.getByLabel('IPv4 address').fill('192.168.10.1')
  await page.getByRole('dialog').getByLabel('Location').fill('Branch Office')
  const registration = page.waitForResponse(
    (response) => response.url() === `${frontendUrl}/api/devices` &&
      response.request().method() === 'POST',
  )
  await page.getByRole('dialog').getByRole('button', { name: 'Register device' }).click()
  expect((await registration).status()).toBe(201)
  const row = page.getByRole('row').filter({ hasText: 'RTR-101' })
  await expect(row).toContainText('Branch Router')
  await expect(row).toContainText('online')
  await expect(page.getByRole('dialog')).not.toBeVisible()
  await expect(page.locator('.alert-count')).toHaveCount(0)
  expect(readDatabase().devices).toEqual([
    ['RTR-101', 'Branch Router', 'router', '192.168.10.1', 'online', 'Branch Office'],
  ])

  await page.getByRole('button', { name: 'Register device', exact: true }).click()
  await page.getByLabel('Device ID').fill('RTR-101')
  await page.getByRole('dialog').getByLabel('Device name').fill('Duplicate')
  await page.getByLabel('IPv4 address').fill('192.168.10.2')
  await page.getByRole('dialog').getByRole('button', { name: 'Register device' }).click()
  await expect(page.getByText('Device already exists').first()).toBeVisible()
  expect(readDatabase().devices).toHaveLength(1)
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button', { name: 'Close', exact: true }).click()

  await row.getByRole('button', { name: 'Set offline' }).click()
  await expect(row).toContainText('offline')
  await expect(page.locator('.alert-count')).toHaveText('1')
  await page.getByRole('button', { name: 'Alerts', exact: true }).click()
  await expect(page.getByText('Device RTR-101 transitioned from online to offline.')).toBeVisible()
  const stored = readDatabase()
  expect(stored.devices[0][4]).toBe('offline')
  expect(stored.alerts).toEqual([['RTR-101', 'Device RTR-101 transitioned from online to offline.']])

  await stopProcess(api)
  api = await startApi()
  await page.reload()
  await expect(page.getByRole('row').filter({ hasText: 'RTR-101' })).toContainText('offline')
  await expect(page.locator('.alert-count')).toHaveText('1')
  await page.getByRole('button', { name: 'Alerts', exact: true }).click()
  await expect(page.getByText('Device RTR-101 transitioned from online to offline.')).toBeVisible()

  await page.getByRole('button', { name: 'Devices', exact: true }).click()
  await page.getByRole('row').filter({ hasText: 'RTR-101' }).getByRole('button', { name: 'Set online' }).click()
  await expect(page.getByRole('row').filter({ hasText: 'RTR-101' })).toContainText('online')
  await expect(page.locator('.alert-count')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Alerts', exact: true })).toHaveAccessibleDescription('0 offline devices')
  await page.getByRole('button', { name: 'Alerts', exact: true }).click()
  await expect(page.getByText('Device RTR-101 transitioned from online to offline.')).toBeVisible()
  expect(readDatabase().alerts).toEqual(stored.alerts)
})

test('counts offline devices rather than alert history and keeps the count on failed updates', async ({ page }) => {
  let devices = [
    { device_id: 'OFF-1', name: 'Router One', device_type: 'router', ip_address: '192.168.1.1', status: 'offline', location: null },
    { device_id: 'OFF-2', name: 'Router Two', device_type: 'router', ip_address: '192.168.1.2', status: 'offline', location: null },
    { device_id: 'ON-1', name: 'Server One', device_type: 'server', ip_address: '192.168.1.3', status: 'online', location: null },
  ]
  let failUpdate = false
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({ json: devices }))
  await page.route(`${frontendUrl}/api/devices/OFF-1/status`, (route) => {
    if (failUpdate) return route.fulfill({ status: 500, json: { detail: 'Status update failed' } })
    devices = devices.map((device) =>
      device.device_id === 'OFF-1'
        ? { ...device, status: device.status === 'offline' ? 'online' : 'offline' }
        : device,
    )
    return route.fulfill({ json: devices[0] })
  })
  await page.route(`${frontendUrl}/api/alerts`, (route) => route.fulfill({
    json: [1, 2, 3].map((id) => ({
      device_id: 'OFF-1', message: `Historical event ${id}`, timestamp: `2026-12-17T00:00:0${id}Z`,
    })),
  }))

  await page.goto(frontendUrl)
  const badge = page.locator('.alert-count')
  await expect(badge).toHaveText('2')
  const labelBounds = await page.locator('.alerts-label > span').boundingBox()
  const badgeBounds = await badge.boundingBox()
  if (!labelBounds || !badgeBounds) throw new Error('Alerts label and count must be visible')
  expect(badgeBounds.x).toBeGreaterThanOrEqual(labelBounds.x + labelBounds.width)
  expect(badgeBounds.y).toBeLessThan(labelBounds.y)
  await expect(badge).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  const row = page.getByRole('row').filter({ hasText: 'OFF-1' })
  await row.getByRole('button', { name: 'Set online' }).click()
  await expect(badge).toHaveText('1')
  await row.getByRole('button', { name: 'Set offline' }).click()
  await expect(badge).toHaveText('2')

  failUpdate = true
  await row.getByRole('button', { name: 'Set online' }).click()
  await expect(page.getByRole('alert')).toHaveText('Status update failed')
  await expect(badge).toHaveText('2')
  await page.getByRole('button', { name: 'Alerts', exact: true }).click()
  await expect(page.getByText('3 total')).toBeVisible()
  await expect(badge).toHaveText('2')
})

test('opens a modal registration dialog with keyboard support on phone, tablet, and desktop screens', async ({ page }) => {
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({
    json: [{
      device_id: 'RESPONSIVE-DEVICE',
      name: 'BranchRouter'.repeat(12),
      device_type: 'router',
      ip_address: '192.168.1.1',
      status: 'offline',
      location: 'Building'.repeat(20),
    }],
  }))
  await page.route(`${frontendUrl}/api/alerts`, (route) => route.fulfill({
    json: [{
      device_id: 'RESPONSIVE-DEVICE',
      message: 'Device offline notification '.repeat(12),
      timestamp: '2026-12-17T00:00:00Z',
    }],
  }))

  for (const width of [320, 390, 768, 1280]) {
    const height = width <= 430 ? 640 : 900
    await page.setViewportSize({ width, height })
    await page.goto(frontendUrl)
    await expect(page.getByRole('row').filter({ hasText: 'RESPONSIVE-DEVICE' })).toBeVisible()
    await expect(page.getByLabel('Device ID')).not.toBeVisible()
    const toggle = page.getByRole('button', { name: 'Register device', exact: true })
    await toggle.focus()
    await page.keyboard.press('Enter')
    const dialog = page.getByRole('dialog', { name: 'Register a device' })
    await expect(dialog).toBeVisible()
    await dialog.getByRole('button', { name: 'Close', exact: true }).focus()
    await page.keyboard.press('Tab')
    await expect(page.getByLabel('Device ID')).toBeFocused()
    await page.keyboard.press('Shift+Tab')
    await expect(dialog.getByRole('button', { name: 'Close', exact: true })).toBeFocused()
    await expect(page.getByLabel('Device ID')).toBeVisible()
    await expect(dialog.locator('.form-grid .required-marker')).toHaveCount(4)
    await expect(dialog.locator('.form-grid .required-marker').first()).toHaveCSS('color', 'rgb(186, 53, 44)')
    await expect(page.getByLabel('Device ID')).toHaveAttribute('required', '')
    await expect(dialog.getByLabel('Location')).not.toHaveAttribute('required', '')
    await page.getByLabel('Device ID').fill('DRAFT')
    await dialog.getByRole('button', { name: 'Close', exact: true }).click()
    await expect(page.getByLabel('Device ID')).not.toBeVisible()
    await expect(toggle).toBeFocused()
    await page.getByRole('button', { name: 'Register device', exact: true }).click()
    await expect(page.getByLabel('Device ID')).toHaveValue('DRAFT')
    const dialogBounds = await dialog.boundingBox()
    if (!dialogBounds) throw new Error('Registration dialog must be visible')
    expect(dialogBounds.x).toBeGreaterThanOrEqual(0)
    expect(dialogBounds.y).toBeGreaterThanOrEqual(0)
    expect(dialogBounds.x + dialogBounds.width).toBeLessThanOrEqual(width)
    expect(dialogBounds.y + dialogBounds.height).toBeLessThanOrEqual(height)
    expect(await page.evaluate('document.querySelector("#device-registration").scrollWidth <= document.querySelector("#device-registration").clientWidth')).toBe(true)
    await page.keyboard.press('Escape')
    await expect(dialog).not.toBeVisible()
    await expect(toggle).toBeFocused()
    expect(await page.evaluate('document.documentElement.scrollWidth')).toBeLessThanOrEqual(width)

    await page.getByRole('button', { name: 'Alerts', exact: true }).click()
    await expect(page.locator('.alert-item')).toBeVisible()
    expect(await page.evaluate('document.documentElement.scrollWidth')).toBeLessThanOrEqual(width)
  }
})

test('filters, sorts, paginates, and refreshes the dashboard inventory and summary cards', async ({ page }) => {
  let devices = Array.from({ length: 12 }, (_, index) => ({
    device_id: `DEV-${String(index + 1).padStart(2, '0')}`,
    name: `Device ${String(index + 1).padStart(2, '0')}`,
    device_type: 'router',
    ip_address: `192.168.1.${index + 1}`,
    status: index < 2 ? 'offline' : 'online',
    location: `Zone ${index + 1}`,
  }))
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({ json: devices }))
  await page.goto(frontendUrl)
  await expect(page.locator('.summary-card--total strong')).toHaveText('12')
  await expect(page.locator('.summary-card--online strong')).toHaveText('10')
  await expect(page.locator('.summary-card--offline strong')).toHaveText('2')
  await expect(page.locator('.summary-card--alerts strong')).toHaveText('2')

  const search = page.getByRole('searchbox', { name: 'Search devices' })
  await search.fill('zone 12')
  await expect(page.getByRole('row').filter({ hasText: 'DEV-12' })).toBeVisible()
  await expect(page.getByText('Showing 1-1 of 1 device', { exact: true })).toBeVisible()
  await search.fill('not-a-device')
  await expect(page.getByText('No devices match your search.')).toBeVisible()
  await search.fill('')
  await page.getByLabel('Rows per page').selectOption('5')
  await expect(page.getByText('Showing 1-5 of 12 devices', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Next page' }).click()
  await expect(page.getByText('Showing 6-10 of 12 devices', { exact: true })).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: 'DEV-06' })).toBeVisible()
  await page.getByRole('button', { name: 'Sort by device name' }).click()
  await expect(page.getByRole('row').nth(1)).toContainText('DEV-12')
  await page.getByLabel('Rows per page').selectOption('25')
  await page.getByRole('button', { name: 'Sort by IP address' }).click()
  await expect(page.getByRole('row').nth(1)).toContainText('192.168.1.1')
  await expect(page.getByRole('row').nth(2)).toContainText('192.168.1.2')
  await expect(page.getByRole('button', { name: 'Next page' })).toBeDisabled()

  devices = devices.map((device, index) => index === 2 ? { ...device, status: 'offline' } : device)
  await page.getByRole('button', { name: 'Refresh devices', exact: true }).click()
  await expect(page.locator('.summary-card--offline strong')).toHaveText('3')
  await expect(page.locator('.summary-card--online strong')).toHaveText('9')
  await expect(page.locator('.alert-count')).toHaveText('3')
})

test('uses sidebar navigation, the banner registration popup, and the light/dark switch', async ({ page }) => {
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({ json: [] }))
  await page.route(`${frontendUrl}/api/alerts`, (route) => route.fulfill({ json: [] }))
  await page.goto(frontendUrl)
  await page.getByRole('button', { name: 'Open device registration', exact: true }).click()
  await expect(page.getByRole('dialog', { name: 'Register a device' })).toBeVisible()
  await page.getByRole('button', { name: 'Close', exact: true }).click()
  await page.getByRole('switch', { name: 'Dark mode' }).click()
  await expect(page.locator('.app-shell')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('switch', { name: 'Dark mode' }).click()
  await expect(page.locator('.app-shell')).toHaveAttribute('data-theme', 'light')
  await page.getByRole('button', { name: 'View alerts', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Device alerts' })).toBeVisible()
  await page.getByRole('button', { name: 'View devices', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Devices', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'View devices', exact: true })).toHaveAttribute('aria-current', 'page')
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([])
})

test('opens the SK profile and empty Team dropdown on mobile and desktop without changing device state', async ({ page }) => {
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({ json: [] }))
  const profile = page.getByRole('dialog', { name: 'CISCO', exact: true })
  const toggle = page.getByRole('button', { name: 'Open profile', exact: true })

  for (const width of [320, 768, 1280]) {
    await page.setViewportSize({ width, height: 640 })
    await page.goto(frontendUrl)
    await expect(toggle).toHaveText('SK')
    await expect(profile).not.toBeVisible()
    await toggle.focus()
    await page.keyboard.press('Enter')
    await expect(profile).toBeVisible()
    await expect(profile.getByText('Shiva Koppula', { exact: true })).toBeVisible()
    await expect(profile.getByText('shkoppul@cisco.com', { exact: true })).toBeVisible()
    await expect(profile.getByText('05', { exact: true })).toBeVisible()

    for (const [name, url] of [
      ['GitHub', 'https://github.com/Shivakoppula'],
      ['LinkedIn', 'https://www.linkedin.com/in/shiva-koppula'],
    ]) {
      const link = profile.getByRole('link', { name: new RegExp(name) })
      await expect(link).toHaveAttribute('href', url)
      await expect(link).toHaveAttribute('target', '_blank')
      await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    }

    const teamToggle = profile.locator('summary')
    await expect(teamToggle).toContainText('Team')
    await expect(profile.locator('.team-count')).toHaveText('0')
    await expect(profile.locator('.team-count')).toHaveCSS('color', 'rgb(54, 89, 206)')
    await expect(profile.getByText('No team members yet.')).not.toBeVisible()
    await teamToggle.focus()
    await page.keyboard.press('Enter')
    await expect(profile.getByText('No team members yet.')).toBeVisible()
    const bounds = await profile.boundingBox()
    if (!bounds) throw new Error('Profile popup must be visible')
    expect(bounds.x).toBeGreaterThanOrEqual(0)
    expect(bounds.y).toBeGreaterThanOrEqual(0)
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(width)
    expect(bounds.y + bounds.height).toBeLessThanOrEqual(640)
    expect(await page.evaluate('document.documentElement.scrollWidth')).toBeLessThanOrEqual(width)

    await page.keyboard.press('Escape')
    await expect(profile).not.toBeVisible()
    await expect(toggle).toBeFocused()
    await toggle.click()
    await page.getByText('Network Operations Center', { exact: true }).click()
    await expect(profile).not.toBeVisible()
    await page.getByRole('switch', { name: 'Dark mode' }).click()
    await toggle.click()
    await expect(profile).toBeVisible()
    await expect(profile).toHaveCSS('background-color', await page.evaluate('getComputedStyle(document.querySelector(".topbar")).backgroundColor'))
    await profile.getByRole('button', { name: 'Close profile' }).click()
    await expect(profile).not.toBeVisible()
    await expect(page.locator('.summary-card--total strong')).toHaveText('0')
  }
})

test('adds and removes individual team members with a live count on phone and desktop', async ({ page }) => {
  const apiWrites: string[] = []
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.startsWith('/api/') && request.method() !== 'GET') {
      apiWrites.push(request.url())
    }
  })
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({ json: [] }))
  const profile = page.getByRole('dialog', { name: 'CISCO', exact: true })
  const memberDialog = page.getByRole('dialog', { name: 'Add Team Member', exact: true })

  for (const width of [320, 1280]) {
    await page.setViewportSize({ width, height: 640 })
    await page.goto(frontendUrl)
    await page.getByRole('button', { name: 'Open profile', exact: true }).click()
    await profile.locator('summary').click()
    await expect(profile.locator('.team-count')).toHaveText('0')

    for (const [email, role, count] of [
      ['alex.dev@example.com', 'Frontend Developer', '1'],
      ['alex.qa@example.com', 'QA Engineer', '2'],
    ]) {
      await profile.getByRole('button', { name: 'Add Member', exact: true }).click()
      await expect(memberDialog).toBeVisible()
      await memberDialog.getByRole('textbox', { name: 'Name', exact: true }).fill('  Alex Taylor  ')
      await memberDialog.getByRole('textbox', { name: 'Email', exact: true }).fill(email)
      await memberDialog.getByRole('textbox', { name: 'Role', exact: true }).fill(`  ${role}  `)
      const bounds = await memberDialog.boundingBox()
      if (!bounds) throw new Error('Add member dialog must be visible')
      expect(bounds.x).toBeGreaterThanOrEqual(0)
      expect(bounds.y).toBeGreaterThanOrEqual(0)
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(width)
      expect(bounds.y + bounds.height).toBeLessThanOrEqual(640)
      await memberDialog.getByRole('button', { name: 'Add', exact: true }).click()
      await expect(memberDialog).not.toBeVisible()
      await expect(profile).toBeVisible()
      await expect(profile.locator('.team-count')).toHaveText(count)
      const member = profile.getByRole('listitem').filter({ hasText: email })
      await expect(member.getByText('Alex Taylor', { exact: true })).toBeVisible()
      await expect(member.getByText(role, { exact: true })).toBeVisible()
    }

    await profile.getByRole('button', { name: 'Close profile' }).click()
    await page.getByRole('button', { name: 'Open profile', exact: true }).click()
    await expect(profile.locator('.team-count')).toHaveText('2')
    await profile.getByRole('listitem').filter({ hasText: 'alex.dev@example.com' }).getByRole('button', { name: 'Remove Alex Taylor', exact: true }).click()
    await expect(profile.locator('.team-count')).toHaveText('1')
    await expect(profile.getByRole('listitem')).toHaveCount(1)
    await expect(profile.getByRole('listitem')).toContainText('alex.qa@example.com')
    await profile.getByRole('button', { name: 'Remove Alex Taylor', exact: true }).click()
    await expect(profile.locator('.team-count')).toHaveText('0')
    await expect(profile.getByRole('listitem')).toHaveCount(0)
    await expect(profile.getByText('No team members yet.')).toBeVisible()
    expect(await page.evaluate('document.documentElement.scrollWidth')).toBeLessThanOrEqual(width)
    expect(await page.evaluate('Object.keys(localStorage)')).toEqual([])
    expect(await page.evaluate('Object.keys(sessionStorage)')).toEqual([])
  }
  expect(apiWrites).toEqual([])
})

test('validates member fields, cancels without adding, and clears members on refresh', async ({ page }) => {
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({ json: [] }))
  await page.goto(frontendUrl)
  const profile = page.getByRole('dialog', { name: 'CISCO', exact: true })
  const memberDialog = page.getByRole('dialog', { name: 'Add Team Member', exact: true })
  await page.getByRole('button', { name: 'Open profile', exact: true }).click()
  await profile.locator('summary').click()
  const addMember = profile.getByRole('button', { name: 'Add Member', exact: true })
  await addMember.click()
  await memberDialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(memberDialog).toBeVisible()
  await expect(memberDialog.getByRole('textbox', { name: 'Name', exact: true })).toBeFocused()

  await memberDialog.getByRole('textbox', { name: 'Name', exact: true }).fill('   ')
  await memberDialog.getByRole('textbox', { name: 'Email', exact: true }).fill('sam@example.com')
  await memberDialog.getByRole('textbox', { name: 'Role', exact: true }).fill('Engineer')
  await memberDialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(memberDialog.getByRole('alert')).toHaveText('Name, email, and role cannot be blank.')
  await memberDialog.getByRole('textbox', { name: 'Name', exact: true }).fill('Sam Example')
  await memberDialog.getByRole('textbox', { name: 'Email', exact: true }).fill('not-an-email')
  await memberDialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(memberDialog).toBeVisible()
  await expect(memberDialog.getByRole('textbox', { name: 'Email', exact: true })).toBeFocused()
  await memberDialog.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(memberDialog).not.toBeVisible()
  await expect(addMember).toBeFocused()
  await expect(profile.locator('.team-count')).toHaveText('0')

  await addMember.click()
  await page.keyboard.press('Escape')
  await expect(memberDialog).not.toBeVisible()
  await expect(profile).toBeVisible()
  await expect(addMember).toBeFocused()
  await expect(profile.locator('.team-count')).toHaveText('0')
  await addMember.click()
  await memberDialog.getByRole('textbox', { name: 'Email', exact: true }).fill('sam@example.com')
  await memberDialog.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(profile.locator('.team-count')).toHaveText('1')
  await addMember.click()
  await expect(memberDialog.getByRole('textbox', { name: 'Name', exact: true })).toHaveValue('')
  await expect(memberDialog.getByRole('textbox', { name: 'Email', exact: true })).toHaveValue('')
  await expect(memberDialog.getByRole('textbox', { name: 'Role', exact: true })).toHaveValue('')
  await page.keyboard.press('Escape')
  await page.reload()
  await page.getByRole('button', { name: 'Open profile', exact: true }).click()
  await profile.locator('summary').click()
  await expect(profile.locator('.team-count')).toHaveText('0')
  await expect(profile.getByText('No team members yet.')).toBeVisible()
})

test('signs out, rejects incorrect credentials, signs in, and handles an expired session', async ({ page }) => {
  await page.goto(frontendUrl)
  await page.getByRole('button', { name: 'Open profile', exact: true }).click()
  await page.getByRole('button', { name: 'Sign out', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible()
  await page.getByRole('textbox', { name: 'Username', exact: true }).fill(testUsername)
  await page.getByLabel('Password', { exact: true }).fill('incorrect-password')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('Invalid username or password')
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('')
  await page.getByLabel('Password', { exact: true }).fill(testPassword)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Device Monitoring', exact: true })).toBeVisible()
  await page.context().clearCookies()
  await page.getByRole('button', { name: 'Refresh devices', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible()
})

test('viewer accounts can view inventory but cannot register or change device status', async ({ page }) => {
  await page.route(`${frontendUrl}/api/devices`, (route) => route.fulfill({
    json: [{ device_id: 'RTR-101', name: 'Viewer router', device_type: 'router', ip_address: '192.168.1.1', status: 'online', location: null }],
  }))
  const response = await page.request.post(`${frontendUrl}/api/auth/login`, {
    headers: { Origin: frontendUrl },
    data: { username: 'browser-viewer', password: testPassword },
  })
  expect(response.status()).toBe(200)
  await page.goto(frontendUrl)
  await expect(page.getByRole('heading', { name: 'Device Monitoring', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Register device', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Open device registration', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Set offline', exact: true }).first()).toBeDisabled()
  const mutation = await page.request.patch(`${frontendUrl}/api/devices/RTR-101/status`, {
    headers: { Origin: frontendUrl },
    data: { status: 'offline' },
  })
  expect(mutation.status()).toBe(403)
})
