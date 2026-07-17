# Brew3 Landing Page — Design Spec

## 1. Color Palette

| Role              | Name          | Hex       | Usage                                  |
|--------------------|---------------|-----------|-----------------------------------------|
| Primary            | Espresso      | `#3B2417` | Header bg, nav text, headings           |
| Secondary          | Roast         | `#6F4E37` | Buttons, accents, borders               |
| Accent             | Caramel       | `#C88A4A` | CTA buttons, hover states, highlights   |
| Accent Light       | Cream Foam    | `#F3E5D3` | Section backgrounds (menu, contact)     |
| Background         | Off-White     | `#FBF7F2` | Page base background                    |
| Text Primary       | Charcoal      | `#2B2118` | Body copy                               |
| Text Secondary     | Warm Gray     | `#6B5D52` | Subtext, labels, captions               |
| Success            | Sage          | `#4C7A5A` | Form success message                    |
| Error              | Brick         | `#B3392C` | Form validation error text/borders      |
| White              | White         | `#FFFFFF` | Cards, form inputs                      |

## 2. Typography

- **Headings:** `"Fraunces", Georgia, serif` — bold, warm serif for brand character.
  - H1 (hero): 48px / 56px line-height, weight 600
  - H2 (section titles): 32px / 40px, weight 600
  - H3 (menu item names): 20px / 28px, weight 600
- **Body / UI:** `"Inter", -apple-system, sans-serif`
  - Body: 16px / 24px, weight 400
  - Small/labels: 14px / 20px, weight 500
  - Button text: 16px, weight 600, letter-spacing 0.02em
- Load via Google Fonts: `Fraunces:wght@600;700` and `Inter:wght@400;500;600`.

## 3. Layout & Section Order (top to bottom)

1. **Nav bar** — fixed/sticky, transparent-to-solid on scroll. Logo left ("Brew3"), links right (Menu, Contact), height 72px.
2. **Hero section** — full viewport height on desktop (min 600px), background image (coffee shop interior or cup close-up) with `#3B2417` at 60% opacity overlay. Centered content: H1 tagline, subtext, one primary CTA button ("View Menu", Caramel bg, scrolls to menu). Padding: 24px sides on mobile, max-width 1200px container centered.
3. **Menu section** — bg `#F3E5D3`. Section title (H2) centered, subtitle below. Grid of menu item cards below.
4. **Contact section** — bg `#FBF7F2`. Two-column layout on desktop (info/hours left, form right); stacks single-column on mobile.
5. **Footer** — bg `#3B2417`, white text, small, centered: copyright + social icons row.

## 4. Component List

- **NavBar**: logo, 2 links, mobile hamburger menu (collapses below 768px)
- **Hero**: heading, subheading, CTA button, background image/overlay
- **MenuCard** (×5 minimum): item name (H3), 1-line description (Text Secondary), price (Caramel, bold, right-aligned or below), optional tag badge (e.g. "Best Seller")
  - Example items: Espresso ($3.50), Cappuccino ($4.50), Cold Brew ($4.75), Caramel Latte ($5.25), Croissant ($3.25)
- **MenuGrid**: responsive grid, 3 columns desktop, 2 columns tablet, 1 column mobile; gap 24px
- **ContactForm**: fields — Name (text, required), Email (email, required + format validation), Message (textarea, required, min 10 chars). Submit button (Caramel bg, white text, disabled state while invalid/submitting).
  - Inline client-side validation: red border (`#B3392C`) + small error text below field on blur/submit if invalid.
  - Success state: green confirmation message (`#4C7A5A`) replacing form or shown above it after valid submit.
- **ContactInfo**: address, phone, hours list (Text Secondary, 14px)
- **Footer**: copyright text, 3 social icon links

## 5. Spacing & Grid

- Base spacing unit: 8px (use multiples: 8, 16, 24, 32, 48, 64, 96 for section padding)
- Section vertical padding: 96px desktop, 64px tablet, 48px mobile
- Container max-width: 1200px, centered, 24px horizontal gutter on mobile
- Card padding: 24px, border-radius: 12px, subtle shadow `0 2px 8px rgba(43,33,24,0.08)`

## 6. Responsive Breakpoints

| Breakpoint | Width       | Notes                                          |
|------------|-------------|-------------------------------------------------|
| Mobile     | < 640px     | Single column everywhere, nav collapses to hamburger, hero text 32px |
| Tablet     | 640–1023px  | Menu grid 2 columns, contact section may stack or use narrower 2-col |
| Desktop    | ≥ 1024px    | Menu grid 3 columns, contact section 2 columns side-by-side |

## 7. Buttons

- Primary: bg `#C88A4A`, text `#FFFFFF`, border-radius 8px, padding 12px 28px, hover darken to `#B3742F`
- Disabled: bg `#D9C5AE`, text `#FFFFFF`, cursor not-allowed
