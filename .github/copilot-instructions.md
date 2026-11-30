# NetPulse project conventions

## Architecture

- Backend: FastAPI in `/app`, running at `http://localhost:8000`.
- Frontend: React + Vite in `/UI_React`, running at `http://localhost:5173`.
- The backend's Pydantic models in `app/models.py` and route declarations in `app/routes/` define the API contract.

## Frontend conventions

- Put API calls in `UI_React/src/api/` and use same-origin `/api` paths. Configure the development proxy with the server-side `API_PROXY_TARGET` setting.
- Put reusable UI components in `UI_React/src/components/`.
- Match API payloads to the Pydantic models and keep explicit loading and error states for asynchronous work.
- Do not hardcode the API origin in components.
- Never commit `.env` files or secrets. Update the appropriate `.env.example` when configuration changes.
