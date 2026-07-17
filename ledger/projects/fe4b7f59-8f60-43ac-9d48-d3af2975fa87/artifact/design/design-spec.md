# Design Spec — Modern Landing Page

## Color Palette
- Background: `#0B0F19` (deep navy-black)
- Surface / cards: `#131826`
- Primary brand: `#6366F1` (indigo)
- Primary hover: `#4F46E5`
- Accent: `#22D3EE` (cyan, used sparingly for highlights/links)
- Text primary: `#F8FAFC`
- Text secondary: `#94A3B8`
- Border/divider: `#1F2937`
- Success/positive (badges, checkmarks): `#34D399`

## Typography
- Font family: `Inter, -apple-system, BlinkMacSystemFont, sans-serif`
- H1 (hero headline): 48px / 56px line-height, weight 700
- H2 (section headline): 32px / 40px, weight 700
- H3 (card title): 20px / 28px, weight 600
- Body: 16px / 26px, weight 400, color text-secondary
- Small/caption: 14px / 20px, weight 500
- Nav links: 15px, weight 500

## Layout Grid
- Max content width: 1140px, centered, 24px horizontal padding on mobile
- 12-column grid, 24px gutter, on desktop
- Section vertical padding: 96px desktop, 56px mobile
- Breakpoints: mobile <640px, tablet 640–1024px, desktop >1024px
- Hero: 2-column (text left ~55%, image/illustration right ~45%) on desktop; stacked on mobile
- Features: 3-column card grid on desktop, 1-column on mobile
- Border radius: 12px (cards/buttons), 8px (inputs)

## Section Order (top to bottom)
1. Nav (sticky)
2. Hero
3. Features
4. About
5. CTA (banner)
6. Footer

## Component Styles

### Nav
- Height 72px, sticky top, background `#0B0F19` with 1px bottom border `#1F2937`
- Left: logo/wordmark. Center/right: 3-4 nav links. Right-most: primary button ("Get Started")
- Background gets subtle blur/opacity on scroll (optional enhancement)

### Hero
- Eyebrow text (small, accent color, uppercase, letter-spacing 0.05em)
- H1 headline, 1-2 lines
- Subheadline: body text, max-width 480px
- Primary CTA button + secondary ghost/text link button, horizontal, 16px gap
- Right side: placeholder illustration/screenshot in a rounded card with subtle shadow

### Features
- Section headline (H2) + short subhead, centered
- 3 cards in a row (stacks to 1 col on mobile), each: icon (40px, accent bg circle), H3 title, body description
- Card style: background `#131826`, 1px border `#1F2937`, 24px padding, 12px radius

### About
- 2-column: text block (left) + image/stat block (right)
- Text: H2 + 2-3 paragraphs of body copy
- Optional stat row: 3 numbers (e.g. "500+ clients") with small labels underneath

### CTA (banner)
- Full-width band, background primary brand color `#6366F1` (or gradient `#6366F1` → `#4F46E5`)
- Centered H2 (white) + short subtext + single button (white bg, primary text color)
- Vertical padding 72px

### Footer
- Background `#0B0F19`, top border `#1F2937`
- 4-column layout: logo+tagline, product links, company links, legal links
- Bottom bar: copyright text (small, text-secondary), centered or left-aligned
- Padding: 64px top, 32px bottom

## Buttons
- Primary: bg `#6366F1`, text white, 12px/24px padding, 8px radius, hover bg `#4F46E5`
- Secondary/ghost: transparent bg, 1px border `#1F2937`, text `#F8FAFC`, same padding/radius
