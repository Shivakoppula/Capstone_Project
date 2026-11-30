import { expect, test } from '@playwright/test'
import { spawn, execFileSync, type ChildProcess } from 'node:child_process'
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
      'from app.db.session import Base, engine; import app.db.models; Base.metadata.create_all(engine)',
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
    await rm(tempDir, { recursive: true, force: true })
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
      if (tempDir) await rm(tempDir, { recursive: true, force: true })
    }
  }
})

test('rejects missing, blank, and invalid IPv4 input without writing to the database', async ({ page }) => {
  let submissions = 0
  page.on('request', (request) => {
    if (request.method() === 'POST' && request.url() === `${frontendUrl}/api/devices`) submissions++
  })
  await page.goto(frontendUrl)
  await expect(page.getByRole('status')).toHaveText('API connected')
  await page.getByRole('button', { name: 'Register device' }).click()
  await expect(page.locator('input[name="device_id"]:invalid')).toHaveCount(1)

  await page.getByLabel('Device ID').fill('   ')
  await page.getByLabel('Device name').fill('Router')
  await page.getByLabel('IPv4 address').fill('192.168.10.1')
  await page.getByRole('button', { name: 'Register device' }).click()
  await expect(page.getByRole('alert')).toHaveText('Device ID and device name cannot be blank.')
  await page.getByLabel('Device ID').fill('INVALID-1')
  await page.getByLabel('Device name').fill('   ')
  await page.getByRole('button', { name: 'Register device' }).click()
  await expect(page.getByRole('alert')).toHaveText('Device ID and device name cannot be blank.')

  await page.getByLabel('Device name').fill('Invalid IP')
  await expect(page.getByLabel('Device ID')).toHaveAttribute('maxlength', '64')
  await expect(page.getByLabel('Device name')).toHaveAttribute('maxlength', '255')
  for (const address of ['999.168.1.1', '192.168.1', '2001:db8::1', '192.168.01.1']) {
    await page.getByLabel('IPv4 address').fill(address)
    await page.getByRole('button', { name: 'Register device' }).click()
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
  expect(readDatabase()).toEqual({ devices: [], alerts: [] })
})

test('registers, updates, and persists the device and alert across an API restart', async ({ page }) => {
  await page.goto(frontendUrl)
  await page.getByLabel('Device ID').fill('  RTR-101  ')
  await page.getByLabel('Device name').fill('  Branch Router  ')
  await page.getByLabel('IPv4 address').fill('192.168.10.1')
  await page.getByLabel('Location').fill('Branch Office')
  const registration = page.waitForResponse(
    (response) => response.url() === `${frontendUrl}/api/devices` &&
      response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: 'Register device' }).click()
  expect((await registration).status()).toBe(201)
  const row = page.getByRole('row').filter({ hasText: 'RTR-101' })
  await expect(row).toContainText('Branch Router')
  await expect(row).toContainText('online')
  expect(readDatabase().devices).toEqual([
    ['RTR-101', 'Branch Router', 'router', '192.168.10.1', 'online', 'Branch Office'],
  ])

  await page.getByLabel('Device ID').fill('RTR-101')
  await page.getByLabel('Device name').fill('Duplicate')
  await page.getByLabel('IPv4 address').fill('192.168.10.2')
  await page.getByRole('button', { name: 'Register device' }).click()
  await expect(page.getByText('Device already exists').first()).toBeVisible()
  expect(readDatabase().devices).toHaveLength(1)

  await row.getByRole('button', { name: 'Set offline' }).click()
  await expect(row).toContainText('offline')
  await page.getByRole('button', { name: 'Alerts', exact: true }).click()
  await expect(page.getByText('Device RTR-101 transitioned from online to offline.')).toBeVisible()
  const stored = readDatabase()
  expect(stored.devices[0][4]).toBe('offline')
  expect(stored.alerts).toEqual([['RTR-101', 'Device RTR-101 transitioned from online to offline.']])

  await stopProcess(api)
  api = await startApi()
  await page.reload()
  await expect(page.getByRole('row').filter({ hasText: 'RTR-101' })).toContainText('offline')
  await page.getByRole('button', { name: 'Alerts', exact: true }).click()
  await expect(page.getByText('Device RTR-101 transitioned from online to offline.')).toBeVisible()
})
