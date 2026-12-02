# CK's Coffee Shop POS — Recipe & Café Operations Edition (v3)

An offline-first, single-terminal café POS built with Flask, SQLite and Bootstrap. It runs locally on Windows/Linux and can be packaged as a Windows installer. The app is intended for one local POS terminal; do not expose it to the public internet.

## What's included

### POS / cart
- Fixed and consolidated POS JavaScript: one cart initialization and one held-order hydration routine (removed duplicate stale scripts and references to missing `window.cart` / `renderCart`).
- Safe menu item-name handling via escaped HTML data attributes and DOM text nodes rather than fragile inline JavaScript string interpolation.
- Add quantities, merge same products, edit quantities, remove items, clear cart, per-table carts, switch to Walk-in, held orders and checkout.
- Server-side quantity, product, recipe, ingredient stock, cash received, discount rule and payment validation. Checkout remains atomic.
- Menu availability is calculated from recipe ingredients and stock. Items with missing/empty recipes or insufficient stock cannot be checked out.

### Menu and recipes (Admin)
- Create new menu item and its recipe directly in the UI under **Recipes & Ingredients → Add Menu Item + Recipe**.
- Configure category/group, unit, selling price, ingredient rows, recipe notes and existing recipes.
- Add ingredients, costs, thresholds and stock adjustments.
- `menu_seed.py` contains 40 café menu entries with mapped starter recipes; no menu entry has an intentionally empty seed recipe.
- Starter recipe quantities/costs are estimates and must be reviewed against actual café portions and supplier prices.

### Purchase management (Admin)
- Supplier/contact records.
- Draft multi-line purchase orders.
- Receive a draft purchase or create-and-receive immediately.
- Goods received update ingredient stock, ingredient ledger, cost and optional expiry batch records.
- Each purchase line uses normalized base units (g, ml, pc or slice), not supplier pack units. Convert a 1 kg purchase to 1,000 g when entering stock.

### Till / shifts
- Cashier opens a shift and enters a starting float.
- Cash sales are linked to that shift.
- Cash expenses entered while the admin has an open shift are linked to it and deducted from expected drawer cash.
- Close shift with actual cash counted; app calculates expected cash and variance.
- Admin can review recent shift reconciliation records.

### Admin discounts
- Configure named percentage discounts, promotions and happy-hour start/end times.
- Staff may apply an active configured rule at checkout; there is no staff-entered unrestricted percentage override.
- Discount is stored with the sale and shown on the receipt.

### Loyalty
- Admin can enable/disable loyalty and configure the KSh-per-point rate and reward threshold.
- Customer profiles can be added from Café Administration.
- When enabled, checkout may select a customer and points/visits are earned on paid sales.
- **Points redemption/rewards are not yet implemented.** The reward threshold setting is saved for the later redemption feature.

### M-Pesa
- Admin configuration UI stores shortcode, passkey, consumer key/secret and callback URL.
- Sensitive app/M-Pesa settings are encrypted in SQLite using a key in the local instance directory.
- Existing manual M-Pesa reference checkout remains available.
- **Live STK Push initiation, Safaricom callback verification and automatic payment confirmation are not implemented yet.** The setup screen is preparatory only; do not enable it for live payments expecting STK functionality.

### Email reporting and backups
- Configure a Gmail sender, Gmail App Password, report recipient, daily email enable/disable and send time from the Admin UI.
- Uses Gmail SMTP over TLS.
- Automated report includes daily totals (sales, cash, M-Pesa, expenses, net after recorded expenses, closed orders), top sellers and an itemized Excel attachment when there are sales.
- Admin can send a test email.
- Configure daily local backups and time from Admin.
- Backups use SQLite's consistent backup API, and are saved as ZIP bundles containing `pos.db`, `secret_key.txt` and restore notes.
- If enabled and authorized, the same backup bundle is uploaded to Google Drive.
- Drive authorization uses a Google OAuth **Desktop client JSON** uploaded through the Admin UI, then a one-time browser authorization. Sign in to the same Google account as the Gmail sender if that is your desired backup account.
- Protect backup ZIPs and Drive access: they include the POS database and the local encryption key required to decrypt saved app secrets. If you set `SECRET_KEY` in `.env`, restore that same key too; do not change it after configuring saved secrets.

### Expiry and trends
- Purchase lines may carry expiry dates and create ingredient batches.
- Tracked batches are depleted FIFO as recipe ingredients are consumed.
- Admin expiry view shows expired batches and batches expiring within 30 days.
- Seven-day daily sales, order counts, top-selling products and busiest order hours.

## First-time Windows setup

1. Install Python **3.11** (64-bit).
2. Open this folder in VS Code or PowerShell.
3. Create the environment and install dependencies:

   ```powershell
   py -3.11 -m venv .venv
   .venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```
4. Initialize the database and first admin:

   ```powershell
   python init_db.py
   ```
   If no users exist, the script asks you to create the first admin. Use a strong password.
5. Start the POS:

   ```powershell
   python run_prod.py
   ```
6. The browser opens to `http://127.0.0.1:5000`. Log in, open **Cash Till**, enter the starting float, then return to POS.

## Gmail setup (from the Admin UI)

1. Create a dedicated Gmail account for the POS.
2. Enable 2-Step Verification on that Gmail account.
3. Create a Gmail App Password.
4. Log into CK POS as Admin and open **Café Admin**.
5. Enter Gmail sender, app password and report recipient; enable the report and select the time; save.
6. Use **Send test email** to verify before relying on daily reports.

Never use the Gmail account's normal password in SMTP settings; use an App Password. The SMTP helper removes spaces from the pasted Gmail App Password.

## Google Drive backup setup (from the Admin UI)

1. In Google Cloud Console, create/select a project, enable Google Drive API, and create an OAuth client ID of type **Desktop app**.
2. Download the client JSON.
3. In Café Admin, upload the client JSON and click **Authorize Google Drive**.
4. Complete Google sign-in and consent in the browser, using the same account you want to own the backup files.
5. Enable Drive backups and daily local backups, set a schedule, and save.
6. Use **Create backup now** and verify the ZIP appears in Drive before relying on the scheduled job.


## Database upgrades and preservation

- `create_app()` performs safe additive database setup and migrations for the new columns/tables; it does not drop old tables.
- Before applying the v2 menu seed to an existing v1 installation, the app makes a timestamped SQLite backup. The one-time seed sync adds missing menu products/ingredients/recipes and updates supplied menu prices/groups for existing names. Review your selling prices after upgrading.
- Legacy `Product`/`Stock` tables and legacy inventory endpoints remain because they still support resale/product stock, reports and old database compatibility. Old Butchery products are deactivated (not deleted) and assigned an Archived group during startup; their historical stock rows are retained but no Butchery location/category is exposed in the café UI.
- Do not copy a blank build-time database over a live `instance/pos.db`.
- Stop the POS before manually restoring a backup. Unzip the backup and restore both `pos.db` and `secret_key.txt` to the application's `instance` directory. Google Drive OAuth token/client files are intentionally not in the backup; reauthorize Drive after restoring.

## Tests and packaging

Run regression tests before deploying:


```powershell
python -m pytest -q
```

The tests cover menu seed completeness/idempotency, recipe checkout stock deduction and rollback, shift opening/closing, discount snapshots, purchase receipt/expiry, admin menu creation and encrypted email settings.

### Build a Windows folder + installer

1. Install Inno Setup 6.
2. Run `build_windows.bat`.
3. The script creates/uses `.venv`, installs dependencies, compiles source, runs tests, builds a separate seed DB in `build_seed`, and packages the app using PyInstaller.
4. The script automatically compiles `KGZ-POS.iss` if it finds Inno Setup in the standard install location. Otherwise open `KGZ-POS.iss` in Inno Setup and compile.
5. Build outputs: `dist/CKS-Coffee-POS` and `installer/CKS-Coffee-POS-Setup.exe`.


### Linux onedir build

```bash
chmod +x build_linux.sh
./build_linux.sh
```

The PyInstaller output is `dist/CKS-Coffee-POS`. The package does not bundle a developer/live database.


## Validation status for this delivered source

- Python syntax compile: validated in this environment.
- Jinja templates: parsed and rendered against representative mock contexts.
- POS JavaScript: rendered and checked with Node.js syntax checker.
- Menu seed data: static inspection confirms 40 products, 62 unique ingredients, 40 recipe mappings and no empty recipe mappings.
- Full pytest run and PyInstaller build: **not run here**, because the environment cannot reach package downloads and Flask/SQLAlchemy dependencies are not installed. Run the test/build scripts on your computer before deployment.


## Café upgrade v4 (2026-11-29)

This version consolidates the recipe-based café POS and the cart core repair. It includes:
- Single cart logic for add/merge, quantity +/- and direct edit, removal, and subtotal calculations.
- Held orders, promotions, checkout, cash and manual M-Pesa reference recording.
- Menu and recipe creation/editing from the Recipes admin page; café-specific starter additions include espresso variants, flat white, macchiato, chai latte, iced drinks, tea, lemon-ginger, pastries, mandazi and toast. Starter recipes/costs are provisional and must be reviewed before use.
- Ingredient inventory, recipe cost, stock alerts, suppliers, draft/received purchase orders, expiry tracking, shift opening/closing, cash variance, customer loyalty points and configurable reward redemption.
- Admin configuration for Gmail daily summaries, local/Drive backup, loyalty, discounts and M-Pesa STK settings.
- Daily sales trend, best-selling items, busiest hours and Excel reports.

**M-Pesa STK Push:** The Admin page stores the Daraja configuration fields, but actual STK initiation, webhook/callback validation and automatic payment confirmation are not integrated in this release. Sales can still record M-Pesa references manually.

**Legacy cleanup:** old butcher inventory products are deactivated and archived on startup. Their historical sales and stock records are retained for reports/compatibility, but that inventory category is no longer shown or selectable in the café interface. Existing menu prices are preserved by the additions-only menu seed; back up the database before upgrading as usual.

## Cart tests

Run the cart logic and page-handler smoke tests with Node.js (Node is test-only; not needed to run Flask):

```bash
node --test tests/cart_core.test.js tests/cart_dom_smoke.test.js
```

The cart smoke test evaluates the POS page's actual inline click/quantity/remove handlers against a small mocked DOM. It is not a full browser test.


## Cart repair v4.1

The POS page previously used a helper that passed hash-prefixed selectors (for example `#menuGrid`) directly to `getElementById`, which requires the ID without `#`. That prevented page event initialization and broke the Add button/cart. The helper now strips a leading hash. Add buttons are also no longer disabled by zero or missing stock while the cart is being built or held; stock is validated by the server at checkout, so this does not authorize selling items without ingredients.

Python tests can be run after installing `requirements.txt`:

```bash
python -m pytest
```

The runtime requirements installation requires an internet connection or a local package cache.


## Packaging and first run


## Requirements
- Windows 10/11 or Linux
- Python 3.11 (64-bit recommended)
- Internet connection during first dependency installation, unless wheels are already available

## First run (development)
1. Extract this folder.
2. Open a terminal in the extracted project directory.
3. Create a virtual environment:
   - Windows: `py -m venv .venv` then `.venv\Scripts\activate`
   - Linux/macOS: `python3 -m venv .venv` then `source .venv/bin/activate`
4. Install dependencies: `python -m pip install -r requirements.txt`
5. Copy `.env.example` to `.env` and set a unique `SECRET_KEY`.
6. Start: `python run_prod.py` (local server; opens the browser automatically).
7. Follow the first-run/admin instructions printed or listed in README.

## Test
- Cart tests: `node --test tests/cart_core.test.js tests/cart_dom_smoke.test.js` (Node.js is only required for tests)
- Python tests: `python -m pytest` after installing requirements


## Data and upgrade safety
- SQLite data is stored under the configured instance folder.
- The app backs up an existing database before certain schema/menu migrations. Still make a manual copy of your database before upgrading.
- Legacy archived inventory is hidden from the café UI, not deleted. Historical order/stock records are retained.
- Starter recipes and unit costs are provisional and must be reviewed against actual recipes and suppliers.

## Integrations
- Daily Gmail reporting requires the sender Gmail account and App Password configured in Café Administration.
- Google Drive backup requires a Google Desktop OAuth client JSON and authorization flow.
- M-Pesa Daraja settings can be stored in Admin; live STK initiation and callback/payment validation are not wired in this version. Manual transaction reference recording remains available.
