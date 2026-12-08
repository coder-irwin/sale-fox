# Sale-Fox Frontend

Sale-Fox is the React/Vite storefront.

## Requirements

- Node.js
- npm

## Install

From this repository's root directory, install the frontend dependencies:

```bash
npm ci
```

## Run locally

Start the development server:

```bash
npm run dev
```

Open **http://localhost:5173** in your browser. Keep the terminal running while you use the
frontend; press Ctrl+C to stop the server.

The frontend sends `/api` requests to `http://127.0.0.1:5077` (or `SALEFOX_API_PORT`) through the Vite proxy
configured in `vite.config.js`; the proxy adds the API token. API-backed features require the separate API service to be available; this
frontend repository does not install or start it.

## Production build

Create a production build with:

```bash
npm run build
```

The generated files are written to `dist/`.

In normal use the Flask app serves this build at http://127.0.0.1:5077 (`../../tools/run_app.sh` builds and starts
both). Lint: `npm run lint` (oxlint).

## Main components

`App.jsx` (search page and tabs), `ModelGroupGrid.jsx` / `ProductCard.jsx` (results), `CompareEverywhere.jsx`
(compare on all stores, offers, GST, per-store Order), `SamsungBulkBotModal.jsx` (order window: store warnings,
profiles, GST, payment, live view, approval bar, UPI / bank payment panel, bulk), `OrdersPage.jsx`,
`StoreHealthPage.jsx`, `WishlistPage.jsx` (price alerts). Services in `src/services/`. Design notes:
`../../docs/DESIGN.md`.

Every order stops at the store's final step until you approve it in the order window; the bot never pays by itself.
