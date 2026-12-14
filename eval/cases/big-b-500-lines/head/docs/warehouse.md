# Warehouse

Items, suppliers and carriers are kept in memory, each under its key: an item under its
SKU, a supplier under its code, a carrier under its id.

## Shipping

- Standard shipping is free for orders of 50.00 or more; express never is.
- A parcel over 2 kg costs 1.50 more per kilo.
- An order is late when it hasn't arrived by its due date: 5 days after shipping for
  standard, 2 for express. `late_orders()` lists them for the morning check.

## Restocking

`restock()` adds a delivery to an item's count; a delivery holds at least one unit.
