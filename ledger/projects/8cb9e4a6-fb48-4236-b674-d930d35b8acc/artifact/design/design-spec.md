# Brew1 Landing Page — Design Spec

## Color Palette
- Espresso (primary dark): `#3B2412`
- Roast (primary brand): `#6F4E37`
- Latte (accent/background): `#F5E6D3`
- Cream (surface/white): `#FFFBF5`
- Caramel (accent/CTA): `#C97D3F`
- Success green (form validation): `#2E7D32`
- Error red (form validation): `#C0392B`
- Text primary: `#2A1B10`
- Text secondary: `#6B5B4F`

## Typography
- Headings: "Fraunces" (serif, Google Fonts), weights 600/700
  - H1: 48px / line-height 1.1 (32px on mobile)
  - H2: 32px / line-height 1.2 (24px on mobile)
  - H3: 22px / line-height 1.3
- Body/UI: "Inter" (sans-serif, Google Fonts), weight 400/500
  - Body: 16px / line-height 1.5
  - Small/labels: 14px
  - Buttons: 16px, weight 600, letter-spacing 0.02em

## Layout & Section Order (single page, top to bottom)
1. **Nav bar** — sticky, height 72px, logo left ("Brew1" in Fraunces 700, Espresso), nav links right (Menu, Contact), background Cream, bottom border 1px `#E8D9C4`.
2. **Hero section** — full-width, min-height 480px (mobile: 400px), background Roast with subtle coffee-bean texture/gradient overlay to Espresso. Centered content: H1 "Brew1 — Coffee Made Honest", subhead (18px, Cream text), primary CTA button "View Menu" (Caramel bg, Cream text, 12px/24px padding, 8px border-radius) linking to menu section.
3. **Menu section** (`id="menu"`) — background Latte, padding 80px vertical (40px mobile). H2 "Our Menu" centered. Grid of item cards: 3 columns desktop, 2 columns tablet, 1 column mobile. Gap 24px. Minimum 5 items:
   - Espresso — $3.00
   - Cappuccino — $4.50
   - Latte — $4.75
   - Cold Brew — $4.25
   - Croissant — $3.50
   - Blueberry Muffin — $3.25
   Each card: Cream background, 12px border-radius, 16px padding, subtle shadow (`0 2px 8px rgba(0,0,0,0.08)`), item name (H3), price (Caramel, 18px, weight 700), 1-line description (Text secondary, 14px).
4. **Contact section** (`id="contact"`) — background Cream, padding 80px vertical (40px mobile), max-width 560px centered form. H2 "Get in Touch". Fields (stacked, 16px gap):
   - Name (text, required)
   - Email (email, required, regex validation)
   - Message (textarea, required, min 10 chars)
   Submit button: full-width on mobile, Caramel bg, disabled state at 60% opacity while invalid. Inline validation: error text 13px Error red below each invalid field, green check icon on valid field on blur. Client-side only (no backend call required) — on valid submit, show success message "Thanks! We'll be in touch." replacing the form.
5. **Footer** — Espresso background, Cream text, 32px padding, centered: "© 2026 Brew1. All rights reserved." + social icon placeholders.

## Responsive Breakpoints
- Mobile: < 640px (single column, nav collapses to hamburger, hero text 32px)
- Tablet: 640–1024px (menu grid 2 columns)
- Desktop: > 1024px (menu grid 3 columns, max content width 1200px centered, 24px side gutters)

## Component List
1. `NavBar` — logo, nav links, mobile hamburger toggle
2. `Hero` — heading, subheading, CTA button
3. `MenuSection` — section heading + `MenuGrid`
4. `MenuCard` — name, price, description (repeatable, 5+ instances)
5. `ContactForm` — `FormField` (label, input/textarea, error message), `SubmitButton`, success state message
6. `Footer` — copyright text, social links

## Spacing Scale
4 / 8 / 12 / 16 / 24 / 32 / 48 / 80 (px) — use consistently for padding/margin across all components.
