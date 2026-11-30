# NetPulse React dashboard

The dashboard is a React + TypeScript + Vite client for the NetPulse FastAPI API.

## Development

```bash
npm install
cp .env.example .env
npm run dev
```

The API origin is configured with `VITE_API_BASE_URL`; it defaults to `http://localhost:8000`. Start FastAPI from the repository root and use its in-memory repository for a local demo.

Run `npm run build` for a production build and `npm run lint` for lint checks. API models and request helpers are in `src/api/`, with screens and reusable components in `src/components/`.
