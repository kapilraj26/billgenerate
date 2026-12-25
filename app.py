"""Sri Karuppiah Thunai - Vegetable Credit Billing System.

Fresh Flask application using Aiven MySQL for storage.
"""

import os
import random
from datetime import datetime
from io import BytesIO

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from mysql.connector import Error as MySQLError

from db import DatabaseNotConfigured, db_cursor, db_transaction
from pdf_utils import build_invoice_pdf

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional in production
    pass


app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-secret-key")

Title_name = "ஸ்ரீ கருப்பையா துணை"
SHOP_NAME = "G.மனோகரன்"
SHOP_PHONE = "9094415150"

# Old Render deployment has stale Aiven DB settings; send its links to the
# working primary site so shared invoice URLs keep opening.
PRIMARY_SITE_URL = os.getenv(
    "PRIMARY_SITE_URL", "https://billgenerate-waf5.vercel.app"
).rstrip("/")
LEGACY_HOSTS = {"billgenerate-a5y4.onrender.com"}


@app.before_request
def redirect_legacy_hosts():
    host = (request.host or "").split(":")[0].lower()
    if host not in LEGACY_HOSTS or not PRIMARY_SITE_URL:
        return None
    path = request.full_path.rstrip("?")
    code = 301 if request.method in ("GET", "HEAD") else 302
    return redirect(PRIMARY_SITE_URL + path, code=code)


# =========================================================
# TEMPLATE HELPERS
# =========================================================

def to_float(value, default=0.0):
    try:
        if value is None or str(value).strip() == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


@app.template_filter("money")
def money_filter(value):
    return f"{to_float(value):,.2f}"


@app.template_filter("nice_date")
def nice_date_filter(value):
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    if hasattr(value, "strftime"):
        return value.strftime("%d/%m/%Y")
    text = str(value or "")
    try:
        return datetime.strptime(text, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return text


@app.context_processor
def inject_shop():
    return {
        "shop_tamil": Title_name,
        "shop_name": SHOP_NAME,
        "shop_phone": SHOP_PHONE,
        "now_year": datetime.now().year,
    }


@app.errorhandler(DatabaseNotConfigured)
def handle_db_not_configured(error):
    return (
        render_template("setup.html", error=str(error)),
        503,
    )


@app.errorhandler(MySQLError)
def handle_mysql_error(error):
    app.logger.exception("Database error: %s", error)
    return (
        render_template(
            "setup.html",
            error=f"Unable to reach the Aiven MySQL database: {error}",
        ),
        503,
    )


# =========================================================
# HOME / BILLING PAGE
# =========================================================

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template("index.html")

    customer = request.form.get("customer", "").strip()
    if not customer:
        flash("Customer name is required.", "error")
        return redirect(url_for("index"))

    received = to_float(request.form.get("received"))
    if received < 0:
        received = 0.0

    products = request.form.getlist("product[]")
    qtys = request.form.getlist("qty[]")
    rates = request.form.getlist("rate[]")

    items = []
    total_qty = 0.0
    grand_total = 0.0

    for product, qty_raw, rate_raw in zip(products, qtys, rates):
        product = product.strip()
        if not product:
            continue
        qty = to_float(qty_raw)
        rate = to_float(rate_raw)
        if qty <= 0 or rate < 0:
            continue
        amount = round(qty * rate, 2)
        total_qty += qty
        grand_total += amount
        items.append(
            {
                "product": product,
                "qty": qty,
                "rate": rate,
                "amount": amount,
            }
        )

    if not items:
        flash("Add at least one product with quantity and rate.", "error")
        return redirect(url_for("index"))

    total_qty = round(total_qty, 2)
    grand_total = round(grand_total, 2)
    today = datetime.now().date()

    with db_transaction() as (conn, cursor):
        cursor.execute(
            """
            SELECT id, customer_name, phone, pending_balance
            FROM customers
            WHERE LOWER(TRIM(customer_name)) = LOWER(TRIM(%s))
            ORDER BY id ASC
            LIMIT 1
            """,
            (customer,),
        )
        customer_data = cursor.fetchone()

        if customer_data:
            customer_id = customer_data["id"]
            pending = to_float(customer_data["pending_balance"])
        else:
            cursor.execute(
                """
                INSERT INTO customers (customer_name, phone, pending_balance)
                VALUES (%s, %s, %s)
                """,
                (customer, None, 0),
            )
            customer_id = cursor.lastrowid
            pending = 0.0

        net_bill = round(grand_total + pending, 2)
        balance = round(net_bill - received, 2)

        bill_no = generate_bill_no(cursor)

        cursor.execute(
            """
            INSERT INTO bills
            (bill_no, customer_id, bill_date, total_qty, grand_total, received, balance)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                bill_no,
                customer_id,
                today,
                total_qty,
                grand_total,
                received,
                balance,
            ),
        )
        bill_id = cursor.lastrowid

        for item in items:
            cursor.execute(
                """
                INSERT INTO bill_items (bill_id, product, quantity, rate, amount)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    bill_id,
                    item["product"],
                    item["qty"],
                    item["rate"],
                    item["amount"],
                ),
            )

        cursor.execute(
            "UPDATE customers SET pending_balance = %s WHERE id = %s",
            (balance, customer_id),
        )

    session["last_bill_no"] = bill_no
    flash("Bill generated successfully.", "success")
    return redirect(url_for("view_bill", bill_no=bill_no))


def generate_bill_no(cursor):
    for _ in range(10):
        candidate = datetime.now().strftime("%d%m%H%M%S") + f"{random.randint(0, 99):02d}"
        cursor.execute("SELECT 1 FROM bills WHERE bill_no = %s", (candidate,))
        if not cursor.fetchone():
            return candidate
    return datetime.now().strftime("%d%m%H%M%S%f")[:18]


# =========================================================
# CUSTOMER SEARCH API
# =========================================================

@app.route("/customer/name/<path:customer_name>")
def search_customer_by_name(customer_name):
    with db_cursor() as (conn, cursor):
        cursor.execute(
            """
            SELECT id, customer_name, phone, pending_balance
            FROM customers
            WHERE LOWER(TRIM(customer_name)) = LOWER(TRIM(%s))
            ORDER BY id ASC
            LIMIT 1
            """,
            (customer_name.strip(),),
        )
        customer_data = cursor.fetchone()

    if customer_data:
        return jsonify(
            {
                "found": True,
                "id": customer_data["id"],
                "name": customer_data["customer_name"],
                "phone": customer_data["phone"] or "",
                "balance": float(customer_data["pending_balance"] or 0),
            }
        )

    return jsonify({"found": False, "name": "", "phone": "", "balance": 0})


@app.route("/api/customers")
def api_customers():
    query = request.args.get("q", "").strip()
    with db_cursor() as (conn, cursor):
        if query:
            like = f"%{query}%"
            cursor.execute(
                """
                SELECT customer_name, pending_balance
                FROM customers
                WHERE customer_name LIKE %s
                ORDER BY customer_name ASC
                LIMIT 10
                """,
                (like,),
            )
        else:
            cursor.execute(
                """
                SELECT customer_name, pending_balance
                FROM customers
                ORDER BY customer_name ASC
                LIMIT 200
                """
            )
        rows = cursor.fetchall()

    return jsonify(
        [
            {
                "name": row["customer_name"],
                "balance": float(row["pending_balance"] or 0),
            }
            for row in rows
        ]
    )


# =========================================================
# BILL VIEW + PDF
# =========================================================

def load_bill(bill_no):
    with db_cursor() as (conn, cursor):
        cursor.execute(
            """
            SELECT
                bills.id,
                bills.bill_no,
                bills.bill_date,
                bills.total_qty,
                bills.grand_total,
                bills.received,
                bills.balance,
                customers.customer_name,
                customers.phone
            FROM bills
            JOIN customers ON bills.customer_id = customers.id
            WHERE bills.bill_no = %s
            LIMIT 1
            """,
            (bill_no,),
        )
        bill = cursor.fetchone()
        if not bill:
            return None

        cursor.execute(
            """
            SELECT product, quantity, rate, amount
            FROM bill_items
            WHERE bill_id = %s
            ORDER BY id ASC
            """,
            (bill["id"],),
        )
        items = cursor.fetchall()

    grand_total = to_float(bill["grand_total"])
    received = to_float(bill["received"])
    balance = to_float(bill["balance"])
    pending = round(balance + received - grand_total, 2)
    net_bill = round(grand_total + pending, 2)

    return {
        "bill_no": bill["bill_no"],
        "bill_date": nice_date_filter(bill["bill_date"]),
        "today": nice_date_filter(bill["bill_date"]),
        "customer": bill["customer_name"],
        "phone": bill["phone"] or "",
        "items": [
            {
                "product": item["product"],
                "qty": to_float(item["quantity"]),
                "rate": to_float(item["rate"]),
                "amount": to_float(item["amount"]),
            }
            for item in items
        ],
        "total_qty": to_float(bill["total_qty"]),
        "grand_total": grand_total,
        "pending": pending,
        "net_bill": net_bill,
        "received": received,
        "balance": balance,
        "shop_tamil": Title_name,
        "shop_name": SHOP_NAME,
        "shop_phone": SHOP_PHONE,
    }


@app.route("/api/share-diag", methods=["POST"])
def share_diag():
    data = request.get_json(silent=True) or {}
    event = str(data.get("event", ""))[:60]
    bill_no = str(data.get("bill_no", ""))[:40]
    detail = str(data.get("detail", ""))[:1000]
    ua = (request.headers.get("User-Agent") or "")[:500]
    try:
        with db_cursor(create_schema=False) as (conn, cur):
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS client_diag (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    event VARCHAR(60),
                    bill_no VARCHAR(40),
                    ua VARCHAR(500),
                    detail VARCHAR(1000)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute(
                "INSERT INTO client_diag (event, bill_no, ua, detail) VALUES (%s, %s, %s, %s)",
                (event, bill_no, ua, detail),
            )
    except Exception:
        app.logger.exception("share diag log failed")
    return ("", 204)


@app.route("/bill/<bill_no>")
def view_bill(bill_no):
    bill = load_bill(bill_no)
    if not bill:
        flash("Bill not found.", "error")
        return redirect(url_for("history"))
    return render_template("invoice.html", bill=bill, **bill)


@app.route("/pdf")
def pdf():
    bill_no = request.args.get("bill_no") or session.get("last_bill_no")
    if bill_no:
        bill = load_bill(bill_no)
        if bill:
            pdf_bytes = build_invoice_pdf(bill)
            return send_file(
                BytesIO(pdf_bytes),
                as_attachment=True,
                download_name=f"invoice-{bill_no}.pdf",
                mimetype="application/pdf",
            )
    flash("Generate a bill first to download the PDF.", "error")
    return redirect(url_for("index"))


@app.route("/bill/<bill_no>/pdf")
def bill_pdf(bill_no):
    bill = load_bill(bill_no)
    if not bill:
        flash("Bill not found.", "error")
        return redirect(url_for("history"))
    pdf_bytes = build_invoice_pdf(bill)
    return send_file(
        BytesIO(pdf_bytes),
        as_attachment=True,
        download_name=f"invoice-{bill_no}.pdf",
        mimetype="application/pdf",
    )


# =========================================================
# HISTORY / DASHBOARD / CUSTOMERS
# =========================================================

@app.route("/history")
def history():
    query = request.args.get("q", "").strip()
    with db_cursor() as (conn, cursor):
        if query:
            like = f"%{query}%"
            cursor.execute(
                """
                SELECT
                    bills.bill_no,
                    customers.customer_name,
                    bills.bill_date,
                    bills.grand_total,
                    bills.balance
                FROM bills
                JOIN customers ON bills.customer_id = customers.id
                WHERE customers.customer_name LIKE %s
                   OR bills.bill_no LIKE %s
                ORDER BY bills.id DESC
                LIMIT 300
                """,
                (like, like),
            )
        else:
            cursor.execute(
                """
                SELECT
                    bills.bill_no,
                    customers.customer_name,
                    bills.bill_date,
                    bills.grand_total,
                    bills.balance
                FROM bills
                JOIN customers ON bills.customer_id = customers.id
                ORDER BY bills.id DESC
                LIMIT 300
                """
            )
        bills = cursor.fetchall()

    return render_template("history.html", bills=bills, query=query)


@app.route("/dashboard")
def dashboard():
    today = datetime.now().date()
    with db_cursor() as (conn, cursor):
        cursor.execute(
            """
            SELECT
                COUNT(*) AS bills,
                COALESCE(SUM(grand_total), 0) AS sales,
                COALESCE(SUM(received), 0) AS received,
                COALESCE(SUM(balance), 0) AS balance
            FROM bills
            WHERE bill_date = %s
            """,
            (today,),
        )
        report = cursor.fetchone()

        cursor.execute(
            """
            SELECT
                COUNT(*) AS bills,
                COALESCE(SUM(grand_total), 0) AS sales,
                COALESCE(SUM(received), 0) AS received
            FROM bills
            """
        )
        overall = cursor.fetchone()

        cursor.execute(
            """
            SELECT
                customer_name,
                phone,
                pending_balance
            FROM customers
            WHERE pending_balance > 0
            ORDER BY pending_balance DESC
            LIMIT 10
            """
        )
        top_dues = cursor.fetchall()

    return render_template(
        "dashboard.html",
        report=report,
        overall=overall,
        top_dues=top_dues,
        today=today,
    )


@app.route("/customers")
def customers():
    query = request.args.get("q", "").strip()
    with db_cursor() as (conn, cursor):
        if query:
            like = f"%{query}%"
            cursor.execute(
                """
                SELECT id, customer_name, phone, pending_balance
                FROM customers
                WHERE customer_name LIKE %s
                ORDER BY pending_balance DESC, customer_name ASC
                LIMIT 300
                """,
                (like,),
            )
        else:
            cursor.execute(
                """
                SELECT id, customer_name, phone, pending_balance
                FROM customers
                ORDER BY pending_balance DESC, customer_name ASC
                LIMIT 300
                """
            )
        rows = cursor.fetchall()
    return render_template("customers.html", customers=rows, query=query)


# =========================================================
# RUN
# =========================================================

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=True)
