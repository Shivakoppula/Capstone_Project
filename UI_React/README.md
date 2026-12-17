# NetPulse React dashboard

The dashboard is a React, TypeScript, and Vite frontend for the NetPulse
FastAPI application. It displays device inventory and alerts, registers
devices, updates device status, and shows API health.

## Dashboard behavior

- The dashboard uses a dark navigation sidebar, a network overview banner,
  live inventory summary cards, and responsive device and alert panels.
- Sidebar links and dashboard tabs open the existing device and alert views.
  The header notification button opens alert history.
- The **SK** header button opens the profile popup. Social links open in a
  new tab. Its **Team** dropdown shows a blue member count, including zero,
  and an empty state when no members are present. Choose **Add Member** to
  open a small form with required name, email, and role fields. **Add**
  appends the member; **Remove** deletes that member. The count updates
  immediately. Closing the form or pressing Escape does not add a member.
  Members are held only in page memory and are cleared on refresh; no
  team-management API or browser storage is used.
- Choose **Register device** to open the registration popup. **Close** or
  Escape dismisses it without discarding entered values. Successful
  registration closes the popup and clears its fields. The banner's
  **Register a Device** button opens the same popup.
- A red `*` marks required fields. Location remains optional.
- A red superscript count appears immediately after **Alerts** and is hidden
  when no devices are offline. It counts currently offline devices, not
  historical alert records. Successful status changes update this UI count;
  bringing a device online reduces it without deleting recorded alerts.
- Total, online, offline, and active-alert cards are calculated from current
  device statuses. Active alerts count offline devices, not past transitions.
- Search, sortable table headings, and pagination operate on the loaded
  inventory in the browser. **Refresh devices** reloads the existing API.
- The sidebar's mode switch changes the current page between light and dark
  themes without storing a preference in the browser.
- Device rows use a card layout on small screens, with full-width action
  buttons and a single-column registration form on narrow phones.

## Development

Set `API_PROXY_TARGET` in `UI_React/.env` to the FastAPI backend origin, then
run:

```powershell
npm install
npm run dev
```

The browser calls the same-origin `/api` path. Vite forwards those requests to
the configured backend origin and removes the `/api` prefix. The Vite setting
is used by the development server for request forwarding.

## Checks

```powershell
npm run build
npm run lint
npm run test:e2e
```

The browser suite is configured by `playwright.config.ts`. It runs the
dashboard against isolated API and frontend servers. On Windows, set
`NETPULSE_TEST_PYTHON` to `python` before running `npm run test:e2e`.

## Source layout

- `src/api/` contains API request helpers and TypeScript data models.
- `src/components/` contains device and alert pages, the device form, and the
  health indicator.
- `src/App.tsx` provides the dashboard shell and navigation.
