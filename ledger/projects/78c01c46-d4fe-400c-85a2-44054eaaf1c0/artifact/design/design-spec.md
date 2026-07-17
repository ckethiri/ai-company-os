# Design Spec: Business Management Dashboard

Single-page dashboard for managing customers, inventory, and orders.

## Color Palette

- Background: `#F7F8FA` (page), `#FFFFFF` (cards/panels)
- Primary: `#2563EB` (buttons, active nav, links)
- Primary hover: `#1D4ED8`
- Secondary/accent: `#0EA5E9` (badges, highlights)
- Text primary: `#111827`
- Text secondary: `#6B7280`
- Border: `#E5E7EB`
- Success: `#16A34A` (in-stock, order fulfilled)
- Warning: `#D97706` (low stock, pending)
- Danger: `#DC2626` (out of stock, cancelled)

## Typography

- Font family: `"Inter", system-ui, -apple-system, sans-serif`
- Page title (h1): 24px / 700 weight / `#111827`
- Section heading (h2): 18px / 600 weight / `#111827`
- Card label (h3): 14px / 600 weight / `#374151`
- Body text: 14px / 400 weight / `#111827`
- Secondary/meta text: 12px / 400 weight / `#6B7280`
- Line height: 1.5 for body, 1.2 for headings

## Layout Notes

- Fixed left sidebar, 220px wide, `#FFFFFF` background, right border `1px solid #E5E7EB`
- Top bar, 64px tall, spans right of sidebar: page title (left), search input (center), user avatar/settings (right)
- Main content area: `padding: 24px`, max-width 1280px, centered
- Grid spacing: 16px gutter between cards, 24px between major sections
- Cards: `border-radius: 8px`, `box-shadow: 0 1px 2px rgba(0,0,0,0.05)`, `padding: 16px`, `1px solid #E5E7EB` border
- Responsive breakpoint: sidebar collapses to icon-only at viewport < 768px

## Navigation (Sidebar, top to bottom)

1. Dashboard (home/overview — default view)
2. Customers
3. Inventory
4. Orders
5. Settings (bottom of sidebar, separated by divider)

Each nav item: icon (20px) + label, 12px vertical padding, active item gets `#2563EB` left border (3px) + light blue background `#EFF6FF`.

## Page Section Order (Dashboard/home view)

1. Top bar (title + search + user menu)
2. Stat cards row (4 cards: Total Customers, Items in Stock, Open Orders, Revenue This Month)
3. Recent Orders table (columns: Order ID, Customer, Status, Total, Date)
4. Low Stock Inventory list (item name, SKU, quantity remaining, reorder button)
5. Recent Customers list (name, email, last order date)

## Component List

- `Sidebar` — nav list with icons, active-state highlight
- `TopBar` — title, search input, user avatar menu
- `StatCard` — icon, label, big number, optional trend delta
- `DataTable` — sortable header row, striped rows, status pill in status column
- `StatusPill` — colored badge (success/warning/danger) with label
- `Button` — primary (filled `#2563EB`), secondary (outlined), sizes: sm (32px) / md (40px)
- `Input` — text input, 40px height, `border: 1px solid #E5E7EB`, focus ring `#2563EB`
- `Card` — generic container per Layout Notes above
- `ListItem` — row with avatar/icon, primary text, secondary text, trailing action
- `Modal` — for add/edit customer, inventory item, or order (centered, 480px width, overlay `rgba(0,0,0,0.4)`)
