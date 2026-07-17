# Brew2 Landing Page — Design Spec

## 1. Color Palette

| Role | Name | Hex |
|---|---|---|
| Primary (dark roast) | Espresso | `#3B2620` |
| Secondary (accent) | Caramel | `#C17A3E` |
| Background (light) | Cream | `#FBF3E7` |
| Background (section alt) | Latte | `#F0E1CC` |
| Text (body) | Charcoal | `#2A211D` |
| Text (muted) | Warm Grey | `#7A6A61` |
| Success (form) | Sage | `#5E8C61` |
| Error (form) | Rust | `#B3432B` |
| Border/Divider | Tan | `#D8C3A5` |

Usage: Espresso for header/nav bg and headings, Caramel for buttons/links/hover states, Cream as main page background, Latte for alternating section backgrounds (menu), Charcoal for body copy.

## 2. Typography

- Headings: `"Poppins", sans-serif` — weight 600/700
  - H1 (hero title): 48px / 56px line-height
  - H2 (section title): 32px / 40px
  - H3 (menu item name): 20px / 28px
- Body: `"Inter", sans-serif` — weight 400/500
  - Base body: 16px / 24px
  - Small/labels: 14px / 20px
- Buttons: Inter, weight 600, 16px, letter-spacing 0.02em, uppercase

Font sourcing: Google Fonts (`Poppins`, `Inter`).

## 3. Layout & Section Order

Single-page layout, max content width 1140px, centered, 24px side padding on mobile.

1. **Nav bar** (sticky, Espresso bg, Cream text) — logo "Brew2" left, links (Menu / Contact) right. Height 72px.
2. **Hero section** — full-width, Cream bg, min-height 560px.
   - Two-column on desktop (55/45 split), stacked on mobile.
   - Left: H1 "Handcrafted Coffee, Brewed With Heart", subhead (18px, Warm Grey), CTA button ("View Menu", Caramel bg, Cream text, 8px radius) linking to menu section.
   - Right: hero image/illustration placeholder (coffee cup), rounded 16px corners, box-shadow subtle.
   - Vertical padding: 96px top/bottom (desktop), 48px (mobile).
3. **Menu section** (`id="menu"`) — Latte bg, padding 80px vertical.
   - H2 "Our Menu" centered, 16px margin-bottom, subtext centered (Warm Grey).
   - Grid of menu cards: 2 columns desktop (grid-gap 24px), 1 column mobile.
   - Minimum 5 items, each card: Cream bg, 12px radius, 20px padding, border 1px Tan.
     - Row layout inside card: item name + price (flex space-between, H3 + Caramel bold price), description below (14px Warm Grey).
   - Sample items: Espresso ($3.50), Cappuccino ($4.25), Caramel Latte ($4.75), Cold Brew ($4.00), Croissant ($3.25), Blueberry Muffin ($3.00).
4. **Contact section** (`id="contact"`) — Cream bg, padding 80px vertical, max-width 560px centered form.
   - H2 "Get In Touch" centered.
   - Form fields (vertical stack, 16px gap):
     - Name (text, required, min 2 chars)
     - Email (email, required, regex validated)
     - Message (textarea, required, min 10 chars, 4 rows)
   - Each field: label above input (14px, Charcoal), input border 1px Tan, radius 8px, padding 12px, focus border Caramel.
   - Inline error text below field (Rust, 13px) shown on blur/submit if invalid.
   - Submit button: full-width, Espresso bg, Cream text, radius 8px, height 48px, disabled state Warm Grey bg while invalid.
   - Success message (Sage text) replaces form on successful submit.
5. **Footer** — Espresso bg, Cream text, centered, 32px padding, copyright + social links row.

## 4. Component List (for frontend implementation)

- `Nav` — logo + anchor links, sticky
- `Hero` — heading, subheading, CTA button, image
- `MenuSection` — heading + `MenuCard` list (5+ items)
- `MenuCard` — name, price, description
- `ContactForm` — `FormField` (Name), `FormField` (Email), `TextAreaField` (Message), `SubmitButton`, `SuccessMessage`
- `FormField` — label, input, error text, validation state
- `Footer` — copyright, links

## 5. Validation Rules (client-side)

- Name: required, trimmed length ≥ 2
- Email: required, matches `^[^\s@]+@[^\s@]+\.[^\s@]+$`
- Message: required, trimmed length ≥ 10
- Validate on submit and on blur; disable submit button until all fields valid; show first invalid field's error inline.
