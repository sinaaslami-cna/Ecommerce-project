"""Flask interface. Run from the project folder: python -m ecommerce.web.app"""

from datetime import date

from flask import Flask, flash, redirect, render_template_string, request, url_for

from ..models import Cart, Payment, PaymentMethod, Product
from ..services import AnalyticsService, AnomalyDetector, Store
from ..utils import ECommerceError, ValidationError

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Online Store</title>
<style>
:root { --accent: #4f46e5; --bg: #f3f4f6; --card: #ffffff; --text: #1f2937; --muted: #6b7280; }
* { box-sizing: border-box; }
body { margin: 0; font-family: "Segoe UI", Arial, sans-serif; background: var(--bg); color: var(--text); }
nav { background: var(--accent); padding: 14px 24px; display: flex; gap: 22px; align-items: center; }
nav b { color: #fff; font-size: 18px; margin-right: 12px; }
nav a { color: #e0e7ff; text-decoration: none; font-weight: 600; }
nav a:hover { color: #fff; }
.wrap { max-width: 1000px; margin: 24px auto; padding: 0 16px; }
.error { background: #fee2e2; color: #991b1b; border-radius: 8px; padding: 10px 14px; margin-bottom: 16px; }
.card { background: var(--card); border-radius: 12px; padding: 18px 22px; margin-bottom: 20px;
        box-shadow: 0 1px 4px rgba(0,0,0,.08); }
h2 { margin: 0 0 12px; font-size: 20px; }
h3 { margin: 16px 0 8px; font-size: 16px; color: var(--muted); }
form { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 6px 0; }
input, select { padding: 8px 10px; border: 1px solid #d1d5db; border-radius: 8px; font-size: 14px; }
button { background: var(--accent); color: #fff; border: 0; border-radius: 8px; padding: 8px 14px;
         font-weight: 600; cursor: pointer; }
button:hover { opacity: .9; }
table { width: 100%; border-collapse: collapse; }
th { text-align: left; color: var(--muted); font-size: 13px; }
th, td { padding: 8px 10px; border-bottom: 1px solid #e5e7eb; }
ul { list-style: none; padding: 0; margin: 0; }
li { padding: 8px 0; border-bottom: 1px solid #e5e7eb; }
.badge { padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; background: #e5e7eb; }
.paid, .completed { background: #d1fae5; color: #065f46; }
.created { background: #fef3c7; color: #92400e; }
.shipped { background: #dbeafe; color: #1e40af; }
.cancelled { background: #fee2e2; color: #991b1b; }
.muted { color: var(--muted); }
.ok { background: #d1fae5; color: #065f46; border-radius: 8px; padding: 10px 14px; margin-bottom: 16px; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 14px; margin-bottom: 20px; }
.stat { background: var(--card); border-radius: 12px; padding: 14px 18px; box-shadow: 0 1px 4px rgba(0,0,0,.08); }
.stat span { display: block; color: var(--muted); font-size: 13px; }
.stat b { font-size: 24px; }
.bar { background: var(--accent); height: 14px; border-radius: 7px; min-width: 2px; }
a { color: var(--accent); }
.grid { display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 8px; }
</style></head><body>
<nav><b>Online Store</b><a href="/">Products &amp; customers</a><a href="/orders">Orders</a>
<a href="/report">Report &amp; search</a><a href="/analytics">Analytics</a></nav>
<div class="wrap">{% for m in get_flashed_messages() %}<div class="ok">{{ m }}</div>{% endfor %}{% if error %}<div class="error">{{ error }}</div>{% endif %}"""

HOME = """<div class="stats">
<div class="stat"><span>Products</span><b>{{ s.catalog|length }}</b></div>
<div class="stat"><span>Customers</span><b>{{ s.customers|length }}</b></div>
<div class="stat"><span>Orders</span><b>{{ s.orders.orders|length }}</b></div>
<div class="stat"><span>Low stock</span><b>{{ low }}</b></div></div>
<div class="card"><h2>Products</h2>
<form method="get"><input name="q" placeholder="Search name" value="{{ q.get('q','') }}">
<input name="min" placeholder="Min price" size="8" value="{{ q.get('min','') }}">
<input name="max" placeholder="Max price" size="8" value="{{ q.get('max','') }}">
<button>Filter</button> <a href="/">Clear</a></form>
<table><tr><th>ID<th>Name<th>Category<th>Price<th>Stock<th>Add stock</tr>
{% for p in products %}<tr><td>{{p.product_id}}<td>{{p.name}}<td>{{p.category}}<td>${{p.price}}
<td>{{p.stock}}{% if p.stock < 5 %} <span class="badge cancelled">low</span>{% endif %}
<td><form method="post" action="/products/{{p.product_id}}"><input name="restock" size="4" placeholder="qty">
<button>Restock</button></form></tr>
{% else %}<tr><td colspan="6" class="muted">No products match.</tr>{% endfor %}</table>
<h3>Add product</h3><form method="post" action="/products">
<input name="id" placeholder="ID"> <input name="name" placeholder="Name">
<input name="price" placeholder="Price"> <input name="stock" placeholder="Stock">
<input name="category" placeholder="Category"> <button>Add product</button></form></div>
<div class="card"><h2>Customers</h2><ul>{% for c in s.customers.values() %}<li>
<form method="post" action="/customers/{{c.customer_id}}"><b>{{c.customer_id}}</b> {{c.name}}
<input name="email" value="{{c.email}}" size="26"> <button>Update e-mail</button></form></li>{% endfor %}</ul>
<h3>Add customer</h3><form method="post" action="/customers"><input name="id" placeholder="ID">
<input name="name" placeholder="Name"> <input name="email" placeholder="Email"> <button>Add customer</button></form></div>"""

ORDERS = """<div class="card"><h2>New order (paid immediately)</h2><form method="post" style="display:block">
<p>Customer <select name="customer">{% for c in s.customers.values() %}<option value="{{c.customer_id}}">{{c.name}}</option>{% endfor %}</select></p>
<div class="grid"><b>Product</b><b>Quantity</b><span></span></div>
{% for i in range(3) %}<div class="grid"><select name="product{{i}}"><option value="">-</option>
{% for p in s.catalog.products %}<option value="{{p.product_id}}">{{p.name}} (${{p.price}}, {{p.stock}} left)</option>{% endfor %}</select>
<input name="qty{{i}}" value="1"><span></span></div>{% endfor %}
<p><input name="code" placeholder="Code: SAVE10, SAVE20, TIERED, BULK5">
<select name="method">{% for m in methods %}<option>{{m.value}}</option>{% endfor %}</select> <button>Create order</button></p></form></div>
<div class="card"><h2>Orders</h2><table><tr><th>ID<th>Customer<th>Total<th>Status<th>Actions</tr>
{% for o in s.orders.orders.values() %}<tr><td><a href="/orders/{{o.order_id}}">{{o.order_id}}</a><td>{{o.customer.name}}<td>${{o.total}}
<td><span class="badge {{o.status.value}}">{{o.status.value}}</span><td>
{% if o.status.value in ('paid', 'shipped') %}<form method="post" action="/orders/{{o.order_id}}/advance" style="display:inline">
<button>{{ 'Ship' if o.status.value == 'paid' else 'Complete' }}</button></form>{% endif %}
{% if o.status.value in ('created', 'paid') %}<form method="post" action="/orders/{{o.order_id}}/cancel" style="display:inline"
onsubmit="return confirm('Cancel this order?')"><button style="background:#dc2626">Cancel</button></form>{% endif %}</tr>
{% else %}<tr><td colspan="5" class="muted">No orders yet.</tr>{% endfor %}</table></div>"""

DETAIL = """<div class="card"><h2>Order {{o.order_id}} <span class="badge {{o.status.value}}">{{o.status.value}}</span></h2>
<p class="muted">{{o.customer.name}} ({{o.customer.email}}) - {{o.created_at.strftime('%Y-%m-%d %H:%M')}} UTC</p>
<table><tr><th>Product<th>Category<th>Unit price<th>Qty<th>Subtotal</tr>
{% for i in o.items %}<tr><td>{{i.product_name}}<td>{{i.category}}<td>${{i.unit_price}}<td>{{i.quantity}}<td>${{i.subtotal}}</tr>{% endfor %}</table>
<h3>Pricing</h3><ul>{% for k, v in o.pricing.items() %}<li>{{k}}: <b>${{v}}</b></li>{% endfor %}</ul>
<h3>Payments</h3><ul>{% for p in o.payments %}<li>{{p.payment_id}} - {{p.method.value}} - ${{p.amount}} -
<span class="badge">{{p.status.value}}</span></li>{% else %}<li class="muted">No payments.</li>{% endfor %}</ul>
<p><a href="/orders">Back to orders</a></p></div>"""

REPORT = """<div class="card"><h2>Monthly summary</h2><table><tr><th>Month<th>Operations<th>Orders<th>Paid<th>Refunded<th>Net</tr>
{% for m, r in summary.items() %}<tr><td>{{m}}<td>{{r.operations}}<td>{{r.orders}}<td>${{r.paid}}<td>${{r.refunded}}<td>${{r.net}}</tr>
{% else %}<tr><td colspan="6" class="muted">No operations yet.</tr>{% endfor %}</table></div>
<div class="card"><h2>Search the operation log</h2><form>From <input type="date" name="start" value="{{ q.get('start','') }}"> to
<input type="date" name="end" value="{{ q.get('end','') }}"> <input name="kind" placeholder="type, e.g. order" value="{{ q.get('kind','') }}">
<input name="min" placeholder="min value" size="8" value="{{ q.get('min','') }}">
<input name="max" placeholder="max value" size="8" value="{{ q.get('max','') }}"> <button>Search</button> <a href="/report">Clear</a></form>
<p class="muted">{{ entries|length }} matching entries</p>
<ul>{% for e in entries %}<li><span class="muted">{{e.timestamp.strftime('%Y-%m-%d %H:%M')}}</span> &nbsp;
<b>{{e.kind}}</b> &nbsp; {{e.value}} &nbsp; <span class="muted">{{e.state}}</span></li>
{% else %}<li class="muted">No matching entries.</li>{% endfor %}</ul></div>"""

ANALYTICS = """<div class="stats">
<div class="stat"><span>Total orders</span><b>{{ stats.total_orders }}</b></div>
<div class="stat"><span>Paid orders</span><b>{{ stats.paid_orders }}</b></div>
<div class="stat"><span>Cancelled</span><b>{{ stats.cancelled_orders }}</b></div>
<div class="stat"><span>Revenue</span><b>${{ stats.total_revenue }}</b></div></div>
<div class="card"><h2>Highlights</h2><ul>
<li>Busiest month: <b>{{ top.busiest_month or '-' }}</b></li>
<li>Most active category: <b>{{ top.top_category or '-' }}</b></li>
<li>Top customers: <b>{{ top.top_customers or '-' }}</b></li></ul></div>
<div class="card"><h2>Most purchased products</h2><table><tr><th>Product<th>Units</tr>
{% for name, qty in stats.most_purchased_products %}<tr><td>{{name}}<td>{{qty}}</tr>
{% else %}<tr><td colspan="2" class="muted">No sales yet.</tr>{% endfor %}</table></div>
<div class="card"><h2>Net income by month</h2>
{% for month, net, pct in bars %}<p>{{month}} - ${{net}}<div class="bar" style="width: {{pct}}%"></div></p>
{% else %}<p class="muted">No paid orders yet.</p>{% endfor %}</div>
<div class="card"><h2>Revenue in other currencies</h2><p>{{converted}}</p>
<p class="muted">Rates of {{ref.as_of}} - {{ref.source}} {{ref.warning}}</p></div>
<div class="card"><h2>Flagged orders (for review)</h2><ul>{% for f in flags %}<li><b>{{f[0]}}</b>: {{f[1]}} - {{f[2]}}</li>
{% else %}<li class="muted">None.</li>{% endfor %}</ul></div>
<div class="card"><h2>Reorder needed (stock below 5)</h2><ul>{% for p in s.catalog.products if p.stock < 5 %}<li>{{p.name}}: {{p.stock}}</li>
{% else %}<li class="muted">All products are sufficiently stocked.</li>{% endfor %}</ul></div>"""


def create_app(data_path="store_data.json") -> Flask:
    app = Flask(__name__)
    app.secret_key = "classroom-demo"  # needed only for flash messages
    store, warning = Store.open(data_path)

    def page(body, error="", **context):
        return render_template_string(PAGE + body + "</div></body></html>", s=store, error=error or warning, **context)

    def back(endpoint, message="", **values):
        store.save(data_path)
        if message:
            flash(message)
        return redirect(url_for(endpoint, **values))

    @app.errorhandler(ECommerceError)
    def domain_error(exc):
        return page("<a href='javascript:history.back()'>Back</a>", str(exc)), 400

    def whole(text):
        try:
            return int(text)
        except ValueError:
            raise ValidationError(f"'{text}' is not a whole number.") from None

    @app.get("/")
    def home():
        q = request.args
        products = store.catalog.search(name=q.get("q") or None, min_price=q.get("min") or None,
                                        max_price=q.get("max") or None)
        low = sum(p.stock < 5 for p in store.catalog.products)
        return page(HOME, products=products, q=q, low=low)

    @app.post("/products")
    def add_product():
        f = request.form
        product = Product(f["id"], f["name"], f["price"], whole(f["stock"]), f["category"] or "general")
        store.catalog.add_product(product)
        return back("home", f"Product {product.name} added.")

    @app.post("/products/<pid>")
    def restock_product(pid):
        product = store.catalog.restock(pid, whole(request.form["restock"]))
        return back("home", f"{product.name} stock is now {product.stock}.")

    @app.post("/customers")
    def add_customer():
        f = request.form
        customer = store.add_customer(f["id"], f["name"], f["email"])
        return back("home", f"Customer {customer.name} added.")

    @app.post("/customers/<cid>")
    def update_customer(cid):
        customer = store.customers.get(cid)
        if customer is None:
            raise ValidationError("Customer not found.")
        customer.update_email(request.form["email"])
        store.log.record("customer_updated", 0, f"{cid} e-mail changed")
        return back("home", f"E-mail of {customer.name} updated.")

    @app.route("/orders", methods=["GET", "POST"])
    def orders():
        if request.method == "GET":
            return page(ORDERS, methods=list(PaymentMethod))
        f = request.form
        customer = store.customers.get(f["customer"])
        if customer is None or f["method"] not in [m.value for m in PaymentMethod]:
            raise ValidationError("Unknown customer or payment method.")
        cart = Cart(customer)
        for i in range(3):  # up to three product lines; empty lines are skipped
            if f.get(f"product{i}"):
                cart.add_item(store.catalog.require_product(f[f"product{i}"]), whole(f[f"qty{i}"]))
        order, _ = store.orders.checkout(cart, f"O{len(store.orders.orders) + 1}", f["code"])
        store.payments.process(order, Payment(f"PAY-{order.order_id}-1", order.total,
                                              PaymentMethod(f["method"])))
        return back("orders", f"Order {order.order_id} created: total ${order.total}.")

    @app.get("/orders/<oid>")
    def order_detail(oid):
        order = store.orders.get_order(oid)
        if order is None:
            raise ValidationError("Order not found.")
        return page(DETAIL, o=order)

    @app.post("/orders/<oid>/<action>")
    def change_order(oid, action):
        order = store.orders.get_order(oid)
        if order is None:
            raise ValidationError("Order not found.")
        if action == "cancel":
            store.orders.cancel_order(order)
        elif order.status.value == "paid":
            store.orders.ship_order(order)
        else:
            store.orders.complete_order(order)
        return back("orders", f"Order {oid} is now {order.status.value}.")

    @app.get("/report")
    def report():
        a = request.args
        try:
            start, end = (date.fromisoformat(a[k]) if a.get(k) else None for k in ("start", "end"))
        except ValueError:
            raise ValidationError("Dates must be YYYY-MM-DD.") from None
        entries = store.log.search(start, end, a.get("kind"), a.get("min") or None, a.get("max") or None)
        return page(REPORT, entries=entries, q=a, summary=store.log.monthly_summary())

    @app.get("/analytics")
    def analytics():
        service = AnalyticsService()
        orders = list(store.orders.orders.values())
        stats = service.sales_statistics(orders)
        ref = store.reference
        total = stats["total_revenue"]
        converted = ", ".join(f"{ref.convert(total, c)} {c}" for c in ref.rates)
        top = service.top_insights(orders)
        top["top_customers"] = ", ".join(f"{name}: {money}" for name, money in top["top_customers"])
        months = [(m, r["net"]) for m, r in store.log.monthly_summary().items() if r["net"] > 0]
        biggest = max((net for _, net in months), default=1)
        bars = [(m, net, int(net / biggest * 100)) for m, net in months]
        return page(ANALYTICS, stats=stats, top=top, ref=ref, bars=bars,
                    converted=converted, flags=AnomalyDetector().detect(orders))

    return app


if __name__ == "__main__":
    create_app().run()
