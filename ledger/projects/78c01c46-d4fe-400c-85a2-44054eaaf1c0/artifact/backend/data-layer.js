/**
 * localStorage data layer for the business dashboard.
 * Provides schema + CRUD helpers for customers, inventory/products, and orders/invoices.
 * Pure JS, no dependencies — load this script before app.js in the final HTML page.
 */

const DB_KEYS = {
  customers: 'biz_customers',
  products: 'biz_products',
  orders: 'biz_orders',
};

const DB_VERSION = 1;
const DB_VERSION_KEY = 'biz_db_version';

function _uid(prefix) {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function _read(key) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : [];
  } catch (e) {
    console.error(`Failed to read ${key} from localStorage`, e);
    return [];
  }
}

function _write(key, records) {
  localStorage.setItem(key, JSON.stringify(records));
}

/* ---------- Schemas (for reference / documentation) ----------
Customer:
  { id, name, email, phone, address, createdAt, lastOrderDate }

Product (inventory item):
  { id, name, sku, quantity, reorderThreshold, price, createdAt }

Order (invoice):
  {
    id, customerId, status ('pending'|'fulfilled'|'cancelled'),
    items: [{ productId, name, quantity, unitPrice }],
    total, date, createdAt
  }
------------------------------------------------------------- */

function seedDatabase() {
  const alreadySeeded = localStorage.getItem(DB_VERSION_KEY);
  if (alreadySeeded) return;

  const now = new Date().toISOString();

  const customers = [
    { id: _uid('cust'), name: 'Jane Doe', email: 'jane@example.com', phone: '555-0101', address: '123 Main St', createdAt: now, lastOrderDate: now },
    { id: _uid('cust'), name: 'Acme Corp', email: 'contact@acme.com', phone: '555-0102', address: '456 Market Ave', createdAt: now, lastOrderDate: null },
  ];

  const products = [
    { id: _uid('prod'), name: 'Widget A', sku: 'WID-A', quantity: 50, reorderThreshold: 10, price: 9.99, createdAt: now },
    { id: _uid('prod'), name: 'Widget B', sku: 'WID-B', quantity: 4, reorderThreshold: 10, price: 19.99, createdAt: now },
  ];

  const orders = [
    {
      id: _uid('ord'),
      customerId: customers[0].id,
      status: 'fulfilled',
      items: [{ productId: products[0].id, name: products[0].name, quantity: 2, unitPrice: products[0].price }],
      total: 2 * products[0].price,
      date: now,
      createdAt: now,
    },
  ];

  _write(DB_KEYS.customers, customers);
  _write(DB_KEYS.products, products);
  _write(DB_KEYS.orders, orders);
  localStorage.setItem(DB_VERSION_KEY, String(DB_VERSION));
}

/* ---------------------- Customers ---------------------- */

const Customers = {
  list() {
    return _read(DB_KEYS.customers);
  },
  get(id) {
    return this.list().find((c) => c.id === id) || null;
  },
  create({ name, email, phone = '', address = '' }) {
    const records = this.list();
    const record = {
      id: _uid('cust'),
      name,
      email,
      phone,
      address,
      createdAt: new Date().toISOString(),
      lastOrderDate: null,
    };
    records.push(record);
    _write(DB_KEYS.customers, records);
    return record;
  },
  update(id, updates) {
    const records = this.list();
    const idx = records.findIndex((c) => c.id === id);
    if (idx === -1) return null;
    records[idx] = { ...records[idx], ...updates, id };
    _write(DB_KEYS.customers, records);
    return records[idx];
  },
  remove(id) {
    const records = this.list().filter((c) => c.id !== id);
    _write(DB_KEYS.customers, records);
    return true;
  },
};

/* ---------------------- Products / Inventory ---------------------- */

const Products = {
  list() {
    return _read(DB_KEYS.products);
  },
  get(id) {
    return this.list().find((p) => p.id === id) || null;
  },
  create({ name, sku, quantity = 0, reorderThreshold = 5, price = 0 }) {
    const records = this.list();
    const record = {
      id: _uid('prod'),
      name,
      sku,
      quantity,
      reorderThreshold,
      price,
      createdAt: new Date().toISOString(),
    };
    records.push(record);
    _write(DB_KEYS.products, records);
    return record;
  },
  update(id, updates) {
    const records = this.list();
    const idx = records.findIndex((p) => p.id === id);
    if (idx === -1) return null;
    records[idx] = { ...records[idx], ...updates, id };
    _write(DB_KEYS.products, records);
    return records[idx];
  },
  remove(id) {
    const records = this.list().filter((p) => p.id !== id);
    _write(DB_KEYS.products, records);
    return true;
  },
  adjustQuantity(id, delta) {
    const record = this.get(id);
    if (!record) return null;
    return this.update(id, { quantity: Math.max(0, record.quantity + delta) });
  },
  lowStock() {
    return this.list().filter((p) => p.quantity <= p.reorderThreshold);
  },
};

/* ---------------------- Orders / Invoices ---------------------- */

const Orders = {
  list() {
    return _read(DB_KEYS.orders);
  },
  get(id) {
    return this.list().find((o) => o.id === id) || null;
  },
  create({ customerId, items, status = 'pending' }) {
    const records = this.list();
    const total = items.reduce((sum, item) => sum + item.quantity * item.unitPrice, 0);
    const now = new Date().toISOString();
    const record = {
      id: _uid('ord'),
      customerId,
      status,
      items,
      total,
      date: now,
      createdAt: now,
    };
    records.push(record);
    _write(DB_KEYS.orders, records);

    items.forEach((item) => Products.adjustQuantity(item.productId, -item.quantity));
    Customers.update(customerId, { lastOrderDate: now });

    return record;
  },
  update(id, updates) {
    const records = this.list();
    const idx = records.findIndex((o) => o.id === id);
    if (idx === -1) return null;
    records[idx] = { ...records[idx], ...updates, id };
    _write(DB_KEYS.orders, records);
    return records[idx];
  },
  setStatus(id, status) {
    return this.update(id, { status });
  },
  remove(id) {
    const records = this.list().filter((o) => o.id !== id);
    _write(DB_KEYS.orders, records);
    return true;
  },
  recent(limit = 5) {
    return [...this.list()]
      .sort((a, b) => new Date(b.date) - new Date(a.date))
      .slice(0, limit);
  },
};

/* ---------------------- Dashboard aggregate stats ---------------------- */

const Stats = {
  summary() {
    const customers = Customers.list();
    const products = Products.list();
    const orders = Orders.list();

    const now = new Date();
    const revenueThisMonth = orders
      .filter((o) => {
        const d = new Date(o.date);
        return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear();
      })
      .reduce((sum, o) => sum + o.total, 0);

    return {
      totalCustomers: customers.length,
      itemsInStock: products.reduce((sum, p) => sum + p.quantity, 0),
      openOrders: orders.filter((o) => o.status === 'pending').length,
      revenueThisMonth,
    };
  },
};

if (typeof window !== 'undefined') {
  seedDatabase();
  window.Customers = Customers;
  window.Products = Products;
  window.Orders = Orders;
  window.Stats = Stats;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { Customers, Products, Orders, Stats, seedDatabase };
}
