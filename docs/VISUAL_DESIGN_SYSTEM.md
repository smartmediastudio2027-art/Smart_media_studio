# Visual Design System — Smart Media Studio

## Design direction
A premium, calm creative workspace built around deep navy surfaces, cool blue highlights and restrained violet ambient lighting. The interface should feel dependable and focused rather than like a generic neon AI dashboard.

## Design principles
- Persian-first and fully RTL-aware; use logical CSS properties and avoid hard-coded left/right layout assumptions.
- Mobile-first layouts with touch targets of at least 40–44 CSS pixels.
- Clear visual hierarchy: workspace identity, primary action, content, then secondary controls.
- Consistent surfaces, border radii, spacing, focus rings and interaction feedback.
- Never communicate feature availability through color alone; pair status colors with visible text.
- Motion is subtle and respects `prefers-reduced-motion`.
- Keep data and security messages readable and honest; do not imply unavailable generation engines are active.

## Core tokens
- Background: `#080d1a`
- Surface: `#101a2d`
- Elevated surface: `#17243b`
- Primary text: `#f4f7ff`
- Muted text: `#a5b2c8`
- Accent: `#a9c8ff`
- Strong accent: `#7da9f4`
- Borders: low-opacity cool blue-grey
- Status: available (green + text), planned (blue + text), connection required (amber + text)

## Components
- Brand mark: custom vector mark in a softly lit rounded tile.
- Top bar: compact identity, locale selector and version label.
- Panels: layered navy surfaces with subtle highlights and clear boundaries.
- Forms: high-contrast labels, large controls, visible keyboard focus and clear disabled states.
- Cards: restrained hover elevation on pointer devices; stable layout on touch devices.
- Module artwork: custom inline SVG line illustrations for script, characters, video and audio modules.
- Guide: localized help panel and interactive onboarding tour with actual UI target highlighting.

## Responsive behavior
- Desktop: four-column module grid and multi-column status/guide cards where space allows.
- Tablet: two-column module grid and simplified header.
- Phone: one-column module cards, stacked forms, full-width upload controls and no horizontal overflow.
- Verify at narrow widths, landscape phone, browser zoom and larger text settings before release.

## Accessibility and localization
- Keep semantic headings and native controls.
- Provide visible focus indicators and accessible names for icon-only decoration (decorative artwork is hidden from assistive technology).
- Respect reduced-motion preferences.
- Use locale-aware direction and translation strings; never embed essential interface copy inside artwork.
- Test Persian, Arabic, Turkish, German, French and English layouts independently.

## Release quality checklist
- [ ] Typecheck, lint and production build pass.
- [ ] Verify responsive layout at phone, tablet and desktop widths.
- [ ] Verify RTL and LTR locale switching without layout regressions.
- [ ] Keyboard-only navigation and screen-reader smoke test.
- [ ] Contrast review for text, muted labels and status indicators.
- [ ] Human visual review on a real Android device.
