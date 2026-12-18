# Architecture

## Layers
| Package | Responsibility |
|---|---|
| `models/` | Domain entities: state, validation, encapsulation |
| `services/` | Workflows and algorithms (checkout, payment, catalog, analytics, inventory, observers) |
| `utils/` | `Money` value object, money conversion and custom exceptions |
| `web/` | Flask pages: products, customers, orders, report, analytics |
| `data/` | Sample reference data (tax rate, exchange rates) |
| `tests/` | Unit tests |
| `admin_console.py` | Store management terminal UI |

Dependencies point one way: `services -> models -> utils`.

## Models and composition
```mermaid
classDiagram
    class Product {+product_id +name +price:Money +stock +category +reduce_stock() +increase_stock() +to_dict() +from_dict()}
    class Customer {+customer_id +name +email +orders +add_order() +update_email()}
    class Cart {+items +total +for_customer() +add_item() +remove_item() +clear()}
    class CartItem {<<frozen>> +product +quantity +subtotal}
    class Order {+order_id +items +total:Money +pricing +status +payment +from_cart() +set_status() +attach_payment()}
    class OrderItem {<<frozen>> +product_id +product_name +category +unit_price +quantity +subtotal}
    class Payment {+payment_id +amount:Money +method +status +mark_completed() +mark_failed() +mark_refunded()}

    Cart "1" *-- "*" CartItem : owns
    Order "1" *-- "*" OrderItem : owns
    Cart --> Customer
    Order --> Customer
    Customer "1" o-- "*" Order : history
    Order "1" --> "*" Payment : attempts
    CartItem --> Product
    OrderItem --> Product : snapshot
```

## Services
```mermaid
classDiagram
    class ProductCatalog {+add_product() +remove_product() +restock() +search() +sort()}
    class OrderService {+checkout() +update_status() +cancel_order() +calculate_total()$ +calculate_discount()$ +calculate_tax()$}
    class PaymentGateway {<<interface>> +charge()}
    class MockPaymentGateway
    class PaymentService {+process()}
    class EventBus {+subscribe() +unsubscribe() +publish()}
    class NotificationService {+messages}
    class AnalyticsService {+sales_statistics() +customer_behavior() +recommend_products()}
    class InventoryService {+create_reorder_report() +apply_reorder()}

    PaymentGateway <|.. MockPaymentGateway
    PaymentService --> PaymentGateway
    OrderService --> EventBus : publishes
    PaymentService --> EventBus : publishes
    NotificationService ..> EventBus : subscribes
```

## Order lifecycle
```mermaid
stateDiagram-v2
    [*] --> CREATED: checkout (stock reduced)
    CREATED --> PAID: payment completed
    CREATED --> CANCELLED: cancel (stock restored)
    PAID --> SHIPPED
    PAID --> CANCELLED: cancel (stock restored, payment refunded)
    SHIPPED --> COMPLETED
```

## Observer / event flow
```mermaid
flowchart TD
    A[Cart] --> B[OrderService.checkout]
    B --> C[Validate cart, stock, discount code, order ID]
    C --> D[Calculate discount and tax]
    D --> E[Create Order, reduce stock]
    E --> F[[order.created]]
    F --> G[PaymentService.process]
    G --> H{Gateway result}
    H -->|success| I[[payment.completed]] --> J[PAID -> SHIPPED -> COMPLETED]
    H -->|declined| K[[payment.failed]]
    J --> L[[order.completed]]
    F -.-> N[NotificationService]
    I -.-> N
    L -.-> N
```

## Algorithms
1. **Order total (all values are `Money`):** subtotal = sum of line subtotals; discount = subtotal x rate; tax = (subtotal - discount) x rate; total = taxable amount + tax. `Decimal`, rounded half-up.
2. **Search / sort:** linear filtering by name, price range and stock; sorting by name, price or stock.
3. **Sales statistics:** cancelled orders are ignored; revenue and daily income count completed payments; most purchased products are counted by product ID.
4. **Recommendation:** in-stock products the customer has not bought, ranked by category bought most (weighted by quantity), then price closest to the customer's average unit price, then stock. Without history, the most popular products are suggested.
5. **Inventory optimisation:** products below the threshold, most urgent first; `apply_reorder` restocks them.
6. **Customer analytics:** average order size (items per order), average order value, average days between orders, favourite category.

## Final-stage additions
```mermaid
classDiagram
    class Money {<<frozen>> +amount +currency +__add__() +__sub__() +__eq__()}
    class DiscountRule {<<abstract>> +calculate() #_raw_discount()*}
    DiscountRule <|-- PercentageDiscount
    DiscountRule <|-- TieredDiscount
    DiscountRule <|-- BulkQuantityDiscount
    OrderService --> DiscountRule
    Product --> Money
    Payment --> Money
    Store *-- ProductCatalog
    Store *-- OrderService
    Store *-- PaymentService
    Store *-- OperationLog
    OperationLog *-- LogEntry
    Store --> ReferenceData
    InventoryService --> ProductCatalog : restock (logged)
    ProductCatalog --> OperationLog : records
    OrderService --> OperationLog : records
    PaymentService --> OperationLog : records
    AnomalyDetector --> AnomalyConfig
```

## Pricing, anomaly rules and persistence
- **Pricing:** `total = (subtotal - discount) + tax`; the discount is chosen by a `DiscountRule` subclass; every step is `Money`, rounded half-up to cents.
- **Anomaly rules** (`AnomalyConfig`): order above 3x the customer's previous average (after 3 orders); more than 3 orders in 10 minutes. They only flag orders for review.
- **Persistence:** `Store.save/load` writes JSON atomically; money and dates are stored as strings; a corrupt file is renamed to `.corrupt` and a seeded store is used.
