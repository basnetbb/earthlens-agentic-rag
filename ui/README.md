# EarthLens web interface

The React and Vite interface provides documentation chat, Landsat scene search,
NDVI analysis, provenance, response feedback, and a six-chart privacy-safe
monitoring dashboard over the EarthLens API.

For local development, start the API at port 8000 and run:

```bash
cd ui
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` and `/artifacts` to the local
FastAPI service.

The application has three primary views:

- **Ask EarthLens** retrieves evidence and generates cited answers.
- **Explore imagery** searches Landsat scenes and calculates quality-masked
  NDVI.
- **Monitoring** displays six aggregate charts over a selectable 7-, 14-, 30-,
  or 90-day window.

Monitoring uses `GET /api/v1/monitoring/summary` and never requests stored
question or answer text. Response feedback is submitted through
`POST /api/v1/feedback`.

Production uses the Nginx container defined in `ui/Dockerfile`. It serves the
compiled single-page application and proxies API and artifact requests to the
`api` Compose service.
