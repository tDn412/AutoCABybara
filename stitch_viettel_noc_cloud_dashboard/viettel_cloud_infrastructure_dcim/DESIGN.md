---
name: Viettel Cloud Infrastructure & DCIM
colors:
  surface: '#f8f9ff'
  surface-dim: '#cbdbf5'
  surface-bright: '#f8f9ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#eff4ff'
  surface-container: '#e5eeff'
  surface-container-high: '#dce9ff'
  surface-container-highest: '#d3e4fe'
  on-surface: '#0b1c30'
  on-surface-variant: '#5e3f3e'
  inverse-surface: '#213145'
  inverse-on-surface: '#eaf1ff'
  outline: '#936e6c'
  outline-variant: '#e8bcba'
  surface-tint: '#bf0027'
  primary: '#bf0027'
  on-primary: '#ffffff'
  primary-container: '#ee0033'
  on-primary-container: '#150001'
  inverse-primary: '#ffb3b0'
  secondary: '#565e74'
  on-secondary: '#ffffff'
  secondary-container: '#dae2fd'
  on-secondary-container: '#5c647a'
  tertiary: '#006397'
  on-tertiary: '#ffffff'
  tertiary-container: '#007dbd'
  on-tertiary-container: '#00050d'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#ffdad8'
  primary-fixed-dim: '#ffb3b0'
  on-primary-fixed: '#410007'
  on-primary-fixed-variant: '#92001b'
  secondary-fixed: '#dae2fd'
  secondary-fixed-dim: '#bec6e0'
  on-secondary-fixed: '#131b2e'
  on-secondary-fixed-variant: '#3f465c'
  tertiary-fixed: '#cce5ff'
  tertiary-fixed-dim: '#93ccff'
  on-tertiary-fixed: '#001d31'
  on-tertiary-fixed-variant: '#004b73'
  background: '#f8f9ff'
  on-background: '#0b1c30'
  surface-variant: '#d3e4fe'
typography:
  display-lg:
    fontFamily: Montserrat
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.02em
  headline-kpi:
    fontFamily: Montserrat
    fontSize: 28px
    fontWeight: '700'
    lineHeight: 34px
    letterSpacing: -0.01em
  headline-title:
    fontFamily: Montserrat
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.01em
  headline-sub:
    fontFamily: Montserrat
    fontSize: 15px
    fontWeight: '600'
    lineHeight: 22px
    letterSpacing: 0em
  body-regular:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0em
  body-medium:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 20px
    letterSpacing: 0em
  body-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
    letterSpacing: 0em
  mono-metric:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 18px
    letterSpacing: -0.01em
  mono-code:
    fontFamily: JetBrains Mono
    fontSize: 11px
    fontWeight: '400'
    lineHeight: 16px
    letterSpacing: 0em
  label-caps:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: '600'
    lineHeight: 14px
    letterSpacing: 0.05em
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  space-2xs: 0.125rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 0.75rem
  space-base: 1rem
  space-lg: 1.25rem
  space-xl: 1.5rem
  space-2xl: 2rem
  space-3xl: 3rem
---

## Brand & Style

This design system establishes a high-density, mission-critical operations environment tailored for enterprise cloud engineers, network architects, and datacenter facility managers. Built around the principles of speed, instant scannability, and relentless clarity, the aesthetic draws inspiration from top-tier monitoring platforms (such as Datadog Light and AWS Management Console) while embodying Viettel's distinct national enterprise vigor.

The system communicates authority, precision, and operational resilience. The visual language is clean, modern, and intentionally restrained: high-contrast typography, razor-sharp alignment, and structural containment prevent cognitive overload across dense telemetry dashboards, rack elevation maps, and real-time topology viewers. 

Interactive feedback is immediate and decisive. Primary actions and brand highlights celebrate Viettel Red without competing with mission-critical status indicators, ensuring operator attention is directed precisely where latency, hardware degradation, or security anomalies occur.

## Colors

The palette operates strictly in a 100% pure light mode to ensure unmatched readability during long shifts in daylight or brightly lit Network Operations Centers (NOCs).

- **Canvas & Surfaces:** The base application canvas rests on a soft, cool gray `#F8F9FA`. Content sits elevated on pure, crisp white surfaces (`#FFFFFF`).
- **Brand Primary:** Viettel Red (`#EE0033`) serves as the signature brand anchor. It is utilized deliberately for global brand elements, high-priority interactive triggers, and key selection states.
- **Structural Slate:** Slate-900 (`#0F172A`) commands core text hierarchies and heavy visual anchors, supported by subtle borders (`#E2E8F0`) that partition high-density data panels without heavy visual weight.
- **Telemetry & Status Indicators:**
  - **Healthy / Optimal:** Text `#28A745`, Container Background `#E8F5E9`, Border `#C8E6C9`
  - **Warning / Degraded:** Text `#D97706` (for text contrast against light backgrounds) / Indicator `#FFB800`, Container Background `#FFF8E1`, Border `#FFE082`
  - **Critical / Fault:** Text `#EE0033`, Container Background `#FDE8E8`, Border `#F8B4B4`
  - **Informational / Provisioning:** Text `#0284C7`, Container Background `#E0F2FE`, Border `#BAE6FD`

## Typography

The typographic engine uses a tripartite system built for analytical hierarchy and speed:

1. **Headlines & Executive KPIs (Montserrat):** Delivers geometric confidence, clarity, and bold structural visibility across top-level summaries, DCIM room metrics, and aggregated metric cards.
2. **Interface & Data Flow (Inter):** Serves as the primary workhorse font across lists, forms, settings, navigation, and tabular descriptions. Its tall x-height and clear apertures ensure effortless legibility across condensed spaces.
3. **Machine & Telemetry Metrics (JetBrains Mono):** Reserved for IP addresses, UUIDs, server rack coordinates (e.g., `HN01-DC2-R14-U22`), latency values, PUE calculations, and terminal logs. Monospaced alignment prevents layout shifts during rapid telemetry streaming.

## Layout & Spacing

The layout philosophy follows an adaptive 12-column fluid grid system optimized for desktop-first enterprise consoles (minimum target 1440px wide, scaling upward to 4K ultra-wide command monitors):

- **Column Gutter:** Fixed 16px (`1rem`) for dense dashboards, expanding to 24px (`1.5rem`) on reporting templates.
- **Canvas Margins:** 24px horizontal safe margin on standard views; 16px within collapsible inspector panels.
- **Operational Density:** Data cells use vertical padding of 6px to 8px; standard form controls conform to an explicit 32px or 36px height standard for maximum vertical data throughput without touching or crowding.
- **Breakpoints:**
  - `desktop-xl` (≥ 1920px): Multi-column side-by-side topologies with live persistent inspect drawers.
  - `desktop` (1280px - 1919px): Standard 12-column operational layout; contextual inspector slides out as an overlay.
  - `tablet` (768px - 1279px): Grid reflows to 6 columns; persistent sidebar collapses to an icon rail (56px width).
  - `mobile` (< 768px): Reflows to single-column card stack; metrics summarize into swipeable ribbons.

## Elevation & Depth

Visual depth is achieved through clean surface differentiation and low-contrast perimeter boundaries rather than heavy drop shadows:

- **Level 0 (Canvas):** Base background `#F8F9FA`, no elevation.
- **Level 1 (Card & Module Surface):** `#FFFFFF` bordered by a crisp `1px solid #E2E8F0` with an ultra-subtle ambient shadow: `box-shadow: 0 1px 3px 0 rgba(15, 23, 42, 0.03), 0 1px 2px -1px rgba(15, 23, 42, 0.02)`.
- **Level 2 (Hovered Cards & Interactive Controls):** Border shifts slightly to `#CBD5E1` with elevated depth: `box-shadow: 0 4px 6px -1px rgba(15, 23, 42, 0.05), 0 2px 4px -2px rgba(15, 23, 42, 0.03)`.
- **Level 3 (Flyouts, Context Menus, Floating Inspector Drawers):** `#FFFFFF` paired with `box-shadow: 0 10px 15px -3px rgba(15, 23, 42, 0.08), 0 4px 6px -4px rgba(15, 23, 42, 0.04)` and `border: 1px solid #CBD5E1`.
- **Level 4 (Critical Modals & Dialogs):** `#FFFFFF` on `#0F172A` scrim with 30% alpha blur (`backdrop-filter: blur(2px)`), `box-shadow: 0 20px 25px -5px rgba(15, 23, 42, 0.12)`.

## Shapes

The design system maintains a sharp, disciplined enterprise geometry:

- **Global Roundedness Standard:** `0.25rem` (4px) for interactive controls, metric tags, and embedded inputs.
- **Card Surfaces & Modals:** `0.375rem` (6px) up to `0.5rem` (8px) for major dashboard containers.
- **Pill Shape (`9999px`):** Exclusively reserved for real-time status badges, system status indicators, and live streaming tags (e.g., active telemetry pings).

## Components

### Buttons
- **Primary:** Background Viettel Red (`#EE0033`), text `#FFFFFF`, font Inter 13px weight 600. Hover: `#D6002E`. Active: `#BA0027`. Focus: ring 2px Viettel Red at 20% opacity.
- **Secondary:** Background `#FFFFFF`, border `1px solid #E2E8F0`, text `#0F172A`. Hover: background `#F8F9FA`, border `#CBD5E1`.
- **Ghost / Utility:** Transparent background, text `#64748B`. Hover: background `#F1F5F9`, text `#0F172A`.

### Status Badges & Chips
- Embedded pill or compact rectangular (4px radius) status indicators:
  - **Healthy:** `#E8F5E9` background, `#28A745` text, matching subtle 1px border `#C8E6C9`. Preceded by a 6px solid `#28A745` pulse dot.
  - **Warning:** `#FFF8E1` background, `#D97706` text, border `#FFE082`.
  - **Critical:** `#FDE8E8` background, `#EE0033` text, border `#F8B4B4`.
- **System Tags:** Background `#F1F5F9`, text `#475569`, mono font (`JetBrains Mono`, 11px) for node labels, rack IDs, and VLAN tags.

### Data Tables
- Header: Background `#F8F9FA`, height 36px, typography uppercase Inter 11px weight 600, color `#64748B`, bottom border `1px solid #E2E8F0`.
- Rows: Background `#FFFFFF`, height 40px (compact mode: 32px), bottom border `1px solid #F1F5F9`. Hover state: `#F8FAFC`.
- Cells: Numerical values right-aligned in `JetBrains Mono`; string and entity names left-aligned in `Inter`.

### Form Fields & Search Inputs
- Height: 32px (dense) or 36px (standard).
- Surface: `#FFFFFF`, border `1px solid #E2E8F0`, border-radius 4px.
- Focus: Border `#EE0033`, box-shadow `0 0 0 2px rgba(238, 0, 51, 0.12)`.
- Value text: Inter 13px `#0F172A`. Placeholder: `#94A3B8`.

### Telemetry & Metric Cards (DCIM)
- Background: `#FFFFFF`, border `1px solid #E2E8F0`, border-radius 6px, padding 16px.
- Title: Montserrat 12px weight 600 uppercase `#64748B`.
- Value: Montserrat 28px weight 700 `#0F172A`, paired with change pill indicator (green or red trend badge).
- Micro-sparklines: Rendered with minimal 1.5px stroke width; primary charts use `#EE0033` or `#0284C7` with linear gradient fills fading to transparent `#FFFFFF`.

### Rack Elevation & DCIM Grid Elements
- Server Blade Units (U-slots): Modular 20px-high horizontal slices with 1px margin separator. Status colored borders (1.5px left border denoting blade operational state). Monospaced server IDs centered.