---
platform: web
reference: "CyberX Exposure Command Center, as described in the supplied product brief"
---

# Design system

## Visual direction
Red Team Arena is a professional security operations workspace. The visual brief explicitly sets a deep navy and near-black command-center interface, guided by the user's CyberX reference description. Use a consistent enterprise product shell and familiar web navigation and controls. Keep security data easy to scan; restrained borders, careful spacing, and clear severity color carry the hierarchy. Avoid gaming motifs, decorative neon, excessive glow, and fabricated operational activity.

## Palette
- Ground: `#080817`
- Sidebar: `#0B0B1C`
- Panels: `#111126`
- Electric blue: `#414BFF`
- Violet: `#792DFF`
- Critical: `#E63955`
- Success: subdued teal, `#38B6A2`
- Primary text: `#F5F5FA`
- Secondary text: `#9292AC`
- Borders: dark blue-violet (`#24243C`)

Color is semantic: severity, selected navigation, and integration state; it is not a proxy for a fabricated risk score.

## Typography and shape
Use the existing Inter Variable family for interface text and JetBrains Mono for measured values, endpoint paths, and technical identifiers. Cards use 12–16px corner radii, thin dark borders, and minimal offset shadows. Keep transitions short and support `prefers-reduced-motion`.

## Signature move
The Exposure Command Center uses an SVG severity distribution ring around the live total finding count. Its segments and legend come from stored analytics. When there are no findings, show a useful empty state instead of a decorative ring.

## Application shell
The fixed left rail carries the Red Team Arena identity, workspace role, primary navigation, settings, documentation, and sign-out. The compact top bar carries page context, API status, documentation, and the signed-in avatar. At phone widths, the rail becomes an accessible slide-over menu.

## Data and states
Render only backend records. For unsupported capabilities (including attack-path correlation and editable account preferences), show an explicit unavailable state. Show loading, error, and empty states for async pages. Keep AI output visibly identified as generated analysis requiring human review.

## Responsive and accessibility rules
Support wide desktop through phone widths without horizontal page overflow. Dense tables can scroll within their container on narrow screens. Maintain visible focus and readable text contrast, provide accessible names for controls, and honor reduced-motion preferences.
