# Assignment 4 — E-Commerce Order Management System

A modular object-oriented platform that manages e-commerce data, optimises order processing and analyses sales. Python 3.10+. The core is pure Python; only the web interface needs Flask.

## Requirement → implementation map

### Stage 1 — Architecture design
| Requirement | Where |
|---|---|
| Model classes: Product, Customer, Order, Cart, Payment | `ecommerce/models/` |
| Composition (Order owns multiple product items) | `Order` → `OrderItem`, `Cart` → `CartItem` |
| Modular structure `models/`, `services/`, `utils/` | the three packages (+ `tests/`) |

### Stage 2 — Basic implementation
| Requirement | Where |
|---|---|
| Class methods for creating orders and adding/removing items | `Order.from_cart`, `Cart.for_customer`, `Cart.add_item`, `Cart.remove_item`, `OrderService.checkout` |
| Static methods for tax / discount | `OrderService.calculate_tax`, `calculate_discount`, `calculate_total` |
| Validation and exceptions | `InvalidProductError`, `EmptyCartError` (+ `InsufficientStockError`, `PaymentError`, `ValidationError`) in `utils/exceptions.py` |
| Core operations: products, orders, payments | `ProductCatalog`, `OrderService`, `PaymentService` |
| **Algorithm:** order total with discount rules and tax | `OrderService.calculate_total` |
| **Algorithm:** search and sorting (name, price, stock) | `ProductCatalog.search`, `ProductCatalog.sort` |
| **Algorithm:** basic sales statistics (daily income, most purchased) | `AnalyticsService.sales_statistics` |

### Stage 3 — Advanced application
| Requirement | Where |
|---|---|
| Observer / Event pattern, notification on order completion | `EventBus` (subject), `NotificationService` (observer) in `services/` |
| Test coverage for all modules, mocked payment service | `tests/` ; payment gateway replaced with `unittest.mock` |
| Immutability of product objects | see "Immutability" below |
| Trade / store management UI | `admin_console.py` (terminal menu) |
| **Algorithm:** recommendation (top 3 similar products) | `AnalyticsService.recommend_products` |
| **Algorithm:** inventory optimisation (reorder below threshold) | `InventoryService` |
| **Algorithm:** customer behaviour analytics (average order size, frequency, favourite category) | `AnalyticsService.customer_behavior` |

## Final assignment criteria
| # | Criterion | Where |
|---|---|---|
| 1 | Operations + log | `services/oplog.py`, recorded by the services |
| 2 | Value object | `Money` in `utils/money.py` |
| 3 | Encapsulation, validation | `models/` |
| 4 | Search (date, type, value) | `OperationLog.search` |
| 5 | Iterative monthly summary | `OperationLog.monthly_summary` |
| 6 | Reference data + fallback | `data/reference_data.json` (sample data) |
| 7 | Inheritance, polymorphism | `services/discounts.py` |
| 8 | Custom exceptions | `utils/exceptions.py` |
| 9 | JSON persistence | `services/store.py` |
| 10 | Unit tests | `tests/` |
| 11 | Domain computation | see below |
| 12 | Anomaly rules | `services/anomaly.py` |
| 13 | Web interface | `web/app.py` |
| 14 | Analytics | `AnalyticsService` |

### Pricing formula (per order, not per period)
`total = (subtotal - discount) + tax`, where `tax = (subtotal - discount) x tax_rate` (18%).
Discount codes: `SAVE10`/`SAVE20` percentage; `TIERED` 5% from 500, 10% from 1000; `BULK5` 15% on lines with 5+ units.
Each monetary step is rounded half-up to 0.01.

### Anomaly rules (defaults in `AnomalyConfig`)
Order above 3x the customer's previous average (needs 3 orders); more than 3 orders in 10 minutes. Flags are for review only: holiday or bulk buyers and card typos are false positives.

### Deviations from the Stage 1 design
Pricing results (`subtotal`, `discount`, `tax`, `total`) are `Money`. Inventory reorders go through `ProductCatalog.restock`, so they are logged. `Store.customers` is read-only.
Added `Money`, `OperationLog`, `Store`, discount classes, anomaly detector and web layer. Prices and totals are now `Money`
instead of `Decimal`. Products stay immutable (only stock changes, through `restock`); customers can change their e-mail through `update_email`. The cart is temporary and not logged or saved.

## Immutability
- `Product`: id, name, price and category have no setters (read-only properties). Stock is the only changing state and is modified solely through the validated methods `reduce_stock` / `increase_stock`.
- `OrderItem` and `CartItem` are frozen dataclasses. An `OrderItem` is a snapshot of name, category and unit price at purchase time, so later changes never alter past orders.
- Collections (`Cart.items`, `Order.items`, `Customer.orders`) are returned as tuples.

## Project structure
```text
ecommerce_stage1_improved/
├── README.md
├── docs/architecture.md        diagrams and algorithm descriptions
└── ecommerce/
    ├── main.py                 end-to-end demo
    ├── admin_console.py        store management UI
    ├── models/                 product, customer, cart, order, payment
    ├── services/               catalog, order_service, payment_service,
    │                           events, notifications, analytics, inventory
    ├── utils/                  exceptions, money
    └── tests/
```

## How to run
Open a terminal in the folder that contains `README.md`:
```bash
pip install -r requirements.txt
python -m ecommerce.web.app                        # web UI: http://127.0.0.1:5000
python -m ecommerce.main                           # demonstration
python -m ecommerce.admin_console                  # store management menu
python -m unittest discover -s ecommerce/tests -v  # all tests
```
(On Windows use `py` if `python` is not recognised.)

## Notes
- Money uses `Decimal` (rounded half-up to 2 places), never `float`.
- Checkout validates everything first and reduces stock last. Demo discount codes: `SAVE10`, `SAVE20`; default tax 18%.
- A declined payment keeps the order unpaid and can be retried; a cancelled order is never charged; cancelling returns items to stock.
- `MockPaymentGateway` is a local simulation; a real provider only needs to implement `PaymentGateway.charge(amount, method)`.
- A failing observer is logged and cannot break checkout or payment.

## AI Usage Statement
AI was used in the tests and documentation sections of this product and improving web. The output generated has been reviewed and verified by ai for technical accuracy,
safety, and originality. README is made with ai.
