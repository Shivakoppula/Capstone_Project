# NetPulse React dashboard

The dashboard is a React + TypeScript + Vite client for the NetPulse FastAPI API.

## Development

```bash
npm install
cp .env.example .env
# Set API_PROXY_TARGET in .env to the FastAPI origin.
npm run dev
```

The browser calls same-origin `/api` endpoints. Vite forwards these requests to
the server-side `API_PROXY_TARGET` in `.env`, stripping `/api` first. For local
development set it to `http://localhost:8000`. This is not a `VITE_` variable
and is not included in the frontend bundle. Restart Vite after changing it.

This hides the internal origin, not the API routes: it does not prevent
unauthorized access. Use authentication and authorization where required.
For production, serve the built frontend using a reverse proxy configured to
forward `/api/` to FastAPI and strip the prefix; Vite is not a production server.

Run `npm run build` for a production build and `npm run lint` for lint checks. API models and request helpers are in `src/api/`, with screens and reusable components in `src/components/`.

For browser and isolated SQLite persistence tests, see the [root testing instructions](../README.md#test). The suite starts its own API and Vite servers on temporary ports.
