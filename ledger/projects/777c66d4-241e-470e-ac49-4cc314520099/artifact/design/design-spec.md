# Brew4 Landing Page — Design Spec

## 1. Color Palette

| Role | Name | Hex |
|---|---|---|
| Primary (dark roast) | Espresso | `#3B2314` |
| Primary accent | Caramel | `#C48B4A` |
| Secondary accent | Cream | `#F4E9DC` |
| Background | Off-white | `#FBF7F2` |
| Text (body) | Charcoal | `#2B2420` |
| Text (muted) | Warm Gray | `#7A6F63` |
| Success (form) | Sage Green | `#4C7A54` |
| Error (form) | Rust Red | `#B3402A` |
| Border/divider | Light Tan | `#E4D6C3` |

## 2. Typography

- **Headings**: `"Fraunces", Georgia, serif` — weight 600 (bold display for hero H1, weight 500 for section headers)
- **Body**: `"Inter", -apple-system, sans-serif` — weight 400, weight 500 for buttons/labels
- Base font size: `16px` (1rem), line-height `1.5`

| Element | Size (mobile) | Size (desktop ≥1024px) | Weight |
|---|---|---|---|
| H1 (hero) | 2rem / 32px | 3.5rem / 56px | 600 |
| H2 (section title) | 1.5rem / 24px | 2.25rem / 36px | 600 |
| H3 (menu item name) | 1.125rem / 18px | 1.25rem / 20px | 500 |
| Body | 1rem / 16px | 1rem / 16px | 400 |
| Small/label | 0.875rem / 14px | 0.875rem / 14px | 500 |

## 3. Layout & Section Order (top to bottom)

1. **Header/Nav** — logo "Brew4" left, anchor links (Menu, Contact) right; sticky, `64px` height
2. **Hero** — full-bleed background image/color (Espresso overlay), centered headline + subhead + CTA button ("View Menu"), min-height `80vh` mobile, `90vh` desktop
3. **Menu** — section title "Our Menu", grid/list of ≥5 items
4. **Contact** — section title "Get in Touch", form (name, email, message) + submit
5. **Footer** — copyright, small text, Cream background

## 4. Responsive Grid / Breakpoints (mobile-first)

- Base (mobile, `0–639px`): single-column flexbox, `16px` side padding, all sections stack vertically
- `sm: 640px`: content max-width `600px`, centered
- `md: 768px`: menu switches from 1-column list to 2-column CSS grid (`grid-template-columns: repeat(2, 1fr)`, `gap: 24px`)
- `lg: 1024px`: menu grid becomes 3-column; hero headline scales up; contact form width caps at `480px` centered
- `xl: 1280px`: page content max-width `1140px`, centered with auto margins

Container padding: `16px` (mobile) → `24px` (md) → `32px` (lg+).
Section vertical spacing: `48px` (mobile) → `80px` (lg+).

## 5. Component List

- `Header` (logo, nav links, mobile hamburger toggle below `md`)
- `Hero` (headline, subheadline, CTA button, background image)
- `Button` (primary: Caramel bg/Cream text; secondary: outline Espresso)
- `MenuSection` (title + `MenuGrid`)
- `MenuItem` card (name, description, price — border `1px solid #E4D6C3`, `12px` radius, `16px` padding)
- `ContactSection` (title + `ContactForm`)
- `ContactForm` fields:
  - Name (text, required, min 2 chars)
  - Email (email, required, regex validation)
  - Message (textarea, required, min 10 chars)
  - Submit button (disabled state until valid)
  - Inline error messages (Rust Red text, `0.875rem`, below each field)
  - Success message (Sage Green) on valid submit
- `Footer` (copyright text, Cream background `#F4E9DC`)

## 6. Menu Items (sample content, ≥5 required)

1. Espresso — $3.00
2. Cappuccino — $4.50
3. Caramel Latte — $5.00
4. Cold Brew — $4.00
5. Mocha — $5.00
6. Croissant — $3.50
