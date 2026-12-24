# Sri Karuppiah Thunai - Vegetable Credit Billing System

Fresh Flask website built from the `billgenerate` codebase, using **Aiven MySQL** as the only database.

## Features

- **New Bill** - customer auto-suggest, automatic previous-balance lookup, product rows with live amount calculation, cash received and balance summary.
- **Invoice** - clean invoice page with Print, Share as image, Download PDF (Tamil fonts included).
- **History** - search bills by customer name or bill number, open invoice, download PDF.
- **Customers** - customer list with pending balances.
- **Dashboard** - today's bills/sales/received/pending, all-time totals and top pending balances.
- **Auto schema** - `customers`, `bills`, `bill_items` tables are created automatically in the Aiven database on first run.

## Aiven MySQL setup

1. Open Aiven Console -> your MySQL service -> **Connection information**.
2. Select the **MySQL** tab (NOT the **MySQLx** tab) and copy `host`, `port`, `user` (`avnadmin`), `password`, and database name (`defaultdb` or your new database). The MySQLx port will fail with `Protocol mismatch`.
3. Create a `.env` file in this folder (copy from `.env.example`):

```env
DB_HOST=your-service.aivencloud.com
DB_PORT=12345
DB_USER=avnadmin
DB_PASSWORD=your-password
DB_NAME=defaultdb
FLASK_SECRET_KEY=some-long-random-secret
```

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000

## Deploy

- **Render / Railway / any Python host**: start command `gunicorn app:app` (already in `Procfile`). Add the same environment variables in the hosting panel.
- **Vercel**: `vercel.json` is included. Add the `DB_*` and `FLASK_SECRET_KEY` environment variables in Vercel project settings, then deploy.

> Do not commit `.env` or database passwords to GitHub.
