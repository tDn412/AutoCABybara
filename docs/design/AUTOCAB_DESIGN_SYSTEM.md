# AUTOCAB_DESIGN_SYSTEM.md

> Clinical light theme for AutoCAB (CAB Studio, blast-radius, advisor).
> Reference points: AWS Console, Datadog Light, GitHub Light.
> Status: **specification only**. No existing code is refactored by this document.

---

## 0. Principles

1. **Evidence over decoration.** Every pixel carries data, state, or structure. If it does neither, delete it.
2. **Borders, not shadows.** Hierarchy comes from 1px borders and background steps. Shadows exist only for floating layers (menus, popovers, modals).
3. **Color is reserved for meaning.** Chrome is gray. Hue appears only for status, selection, and the single primary action.
4. **Never color alone.** Every status = color + icon/glyph + text label (colorblind- and print-safe).
5. **Dense by default.** 13px UI text, 28px table rows, 4px spacing grid. Engineers scan; they don't browse.
6. **Deterministic look.** Same status → same token, everywhere. No ad-hoc hex values in components.

### Anti-"AI slop" ban list

No gradients (except the graph dot grid), glassmorphism/blur, purple/indigo brand washes, emoji as icons, radius > 6px, pill-shaped primary buttons, drop shadows on cards, centered hero sections, decorative illustrations, animated shimmer, "sparkle" iconography for AI features. AI-derived content is labeled by **provenance** (see RAG Evidence), not by ornament.

---

## 1. Color Tokens

### 1.1 Neutrals (Slate)

| Token | Hex | Use |
|---|---|---|
| `--ac-bg-app` | `#F1F5F9` | Application background (slate-100) |
| `--ac-bg-sunken` | `#F8FAFC` | Inset areas: code gutters, graph canvas, table headers (slate-50) |
| `--ac-bg-panel` | `#FFFFFF` | All functional panels, cards, tables, inputs |
| `--ac-bg-hover` | `#F1F5F9` | Row/item hover |
| `--ac-bg-selected` | `#EFF6FF` | Selected row/item (paired with 2px left accent) |
| `--ac-border` | `#E2E8F0` | Default 1px panel/table borders (slate-200) |
| `--ac-border-strong` | `#CBD5E1` | Inputs, dividers needing emphasis (slate-300) |
| `--ac-text` | `#0F172A` | Primary text (slate-900) — 17:1 on white |
| `--ac-text-2` | `#475569` | Secondary text, labels (slate-600) — 7.6:1 |
| `--ac-text-3` | `#64748B` | Tertiary: timestamps, hints (slate-500) — 4.8:1, **white backgrounds only** |
| `--ac-text-disabled` | `#94A3B8` | Disabled only; never for information |

### 1.2 Interactive

| Token | Hex | Use |
|---|---|---|
| `--ac-primary` | `#1D4ED8` | Primary button, links, focus accent (blue-700, 6.7:1 on white) |
| `--ac-primary-hover` | `#1E40AF` | Hover/active |
| `--ac-focus-ring` | `#2563EB` | 2px outline, 1px offset, on all focusable elements |

Exactly **one** primary button per view region. Secondary = white fill + `--ac-border-strong`. Destructive = white fill + critical text, solid critical only inside confirm dialogs.

### 1.3 Layout surface rules

```
App background   #F1F5F9
 └─ Panel        #FFFFFF  + 1px solid #E2E8F0, radius 4px, NO shadow
     └─ Panel header  #F8FAFC + 1px bottom border, 32px high
     └─ Inset (code/graph)  #F8FAFC + 1px border
```

Panels sit 12px apart. Never nest more than two bordered levels; use a divider instead of a third box.

---

## 2. Semantic Status Colors

Each status has a **triad**: `fg` (text/icon), `bg` (pale fill), `border`, plus a `solid` for small markers (dots, left rules, graph nodes). All fg/bg pairs ≥ 7:1 (AAA for 12px text).

| Status | Meaning in AutoCAB | fg | bg | border | solid | Glyph |
|---|---|---|---|---|---|---|
| **Critical** | Critical risk, hard-gate FAIL, syntax error, blocked | `#991B1B` | `#FEF2F2` | `#FCA5A5` | `#DC2626` | ⛔ octagon-x |
| **High** | High risk, impact above limit, escalate | `#9A3412` | `#FFF7ED` | `#FDBA74` | `#EA580C` | ▲ triangle |
| **Warning** | Quorum conflict, needs human review, soft-gate | `#854D0E` | `#FFFBEB` | `#FCD34D` | `#D97706` | ◆ diamond-alert |
| **Safe** | Low risk, gate PASS, compliant | `#166534` | `#F0FDF4` | `#86EFAC` | `#16A34A` | ✓ check |
| **Info** | Informational, in-progress, RAG note | `#1E40AF` | `#EFF6FF` | `#93C5FD` | `#2563EB` | ⓘ circle-i |
| **Neutral** | Unknown, not evaluated, N/A, waived | `#475569` | `#F1F5F9` | `#CBD5E1` | `#94A3B8` | – dash |

(Use an SVG icon set at 12/14/16px, 1.5px stroke. The glyphs above name the shape, not an emoji.)

### Mapping rules (strict)

- **Risk level:** `LOW → Safe`, `MEDIUM → Warning`, `HIGH → High`, `CRITICAL → Critical`.
- **Quorum / coordination conflict:** always **Warning** (amber) — it requires human resolution, not an automatic block. Escalates to Critical only if it blocks a hard gate.
- **Rules-engine verdicts:** `APPROVE → Safe`, `ESCALATE → Warning`, `REJECT → Critical`, `NOT_EVALUATED → Neutral`.
- **Never** use red for anything that isn't a failure/danger, and never use green for "done" when the outcome is unverified. "Completed but unverified" is Neutral.
- Severity ordering must be recoverable without color: Critical > High > Warning > Info > Safe > Neutral, reflected in sort order and label text.
- Status text is uppercase only in badges (11px, 600 weight, +0.04em tracking); sentences remain sentence case.

### Status surfaces

| Pattern | Spec |
|---|---|
| **Badge** | 20px high, 1px border, 2px radius, padding 0 6px, 11px/600, icon 12px + 4px gap |
| **Inline alert / banner** | `bg` fill, 1px `border`, **3px left rule in `solid`**, fg text, 8px 12px padding, icon at left |
| **Dot indicator** | 8px circle in `solid`, always adjacent to a text label |
| **Table row emphasis** | 3px left rule in `solid`; do **not** fill whole rows (keeps striping readable) |

---

## 3. Typography

### 3.1 Families

```css
--ac-font-ui:   "Inter", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
--ac-font-mono: "JetBrains Mono", "SFMono-Regular", ui-monospace, Menlo, Consolas, monospace;
```

Self-host both (telecom networks are often air-gapped; no CDN). Enable on UI text: `font-feature-settings: "cv11", "ss03"`. Enable on all numeric columns: `font-variant-numeric: tabular-nums`. Mono: `font-variant-ligatures: none` (a `!=` must never render as `≠` in a MOP).

### 3.2 Scale (dense)

| Role | Font | Size / Line | Weight | Notes |
|---|---|---|---|---|
| Page title | UI | 18 / 24 | 600 | One per page |
| Panel title | UI | 13 / 20 | 600 | In 32px panel header |
| Body / table cell | UI | 13 / 20 | 400 | Default |
| Dense cell / meta | UI | 12 / 16 | 400 | Tables at "compact" density |
| Label / column header | UI | 11 / 16 | 600 | Uppercase, +0.04em, `--ac-text-2` |
| Badge | UI | 11 / 16 | 600 | See §2 |
| Code (MOP, VIPA, linter) | Mono | 12 / 18 | 400 | Never below 12px |
| Inline code / identifiers | Mono | 0.92em of surrounding | 400 | `bg-sunken`, 1px border, 2px radius, 1px 4px padding |

Max two weights per view: 400 and 600. No italics for emphasis (italic reserved for comments in code).

### 3.3 What gets monospace (non-negotiable)

Monospace: MOP script bodies, VIPA files, Deep Linter output, CR/change IDs, device hostnames, interface names, IPs/CIDRs, VLAN/ASN, hashes/versions, rule IDs, JSON/YAML payloads, graph node labels, timestamps in logs.
Sans: everything else (titles, labels, prose, buttons, navigation).

### 3.4 Density rules

- Base spacing unit **4px**; allowed steps: 4, 8, 12, 16, 24. Panel padding 12px (16px max).
- Control height: **28px** default, 24px compact, 32px only for primary page actions.
- Prefer truncation with tooltip (`text-overflow: ellipsis`) plus a copy affordance for long IDs over wrapping. Middle-truncate hostnames/paths where the suffix matters.
- Right-align numeric columns; left-align text; units live in the header, not every cell.
- Line length for prose ≤ 80ch.

---

## 4. Components

### 4.1 Safety Gates & Status Badges

**Safety Gate** = a hard, deterministic pre-condition on a CR. Rendered as a compact chip in a **Gate Strip** at the top of the CR review (always visible, sticky under the page header).

```
┌─────────────────────────────────────────────────────────────────────┐
│ GATES  [✓ ROLLBACK 1:1]  [▲ IMPACT 12% / 10% LIMIT]  [✓ LINT 0 ERR] │
│        [ⓘ RAG 4 SOURCES]  [◆ QUORUM 1 CONFLICT]                      │
└─────────────────────────────────────────────────────────────────────┘
```

| Gate | Pass | Fail | Pending / N/A |
|---|---|---|---|
| **Rollback 1:1** | Safe — `✓ ROLLBACK 1:1` | Critical — `⛔ NO ROLLBACK 1:1` + count of unmatched steps (`3/14`) | Neutral — `– ROLLBACK NOT EVALUATED` |
| **10% Impact Limit** | Safe — `✓ IMPACT 6% ≤ 10%` | High if 10–25%, Critical if >25% — `▲ IMPACT 18% > 10%` | Neutral |
| **Deep Lint** | Safe — `✓ LINT 0 ERR` | Critical — `⛔ LINT 2 ERR` (+ warn count in Warning) | Neutral |
| **Quorum** | Safe — `✓ QUORUM OK` | Warning — `◆ QUORUM 1 CONFLICT` | Neutral |

Gate chip spec:
- 24px high (slightly taller than a badge), 1px border, 3px radius, padding 0 8px, 6px gap between chips.
- Label in UI 11px/600 uppercase; the **measured value** in Mono 12px/500, tabular-nums. Threshold appears as `value / limit`.
- Clickable: opens the evidence drawer for that gate (the failing steps, the computed numbers). Hover = `--ac-bg-hover` background shift only. Focus ring per §1.2.
- A failed hard gate adds a Critical banner (§2) above the verdict: *"Blocked by: Rollback 1:1, Impact Limit"*. The Approve action is `disabled` (not hidden) with a tooltip naming the blocking gate(s).
- Gate order is fixed (Rollback → Impact → Lint → Quorum → RAG) so engineers build muscle memory.

**Verdict badge** (rules engine): 24px, solid `fg` text on `bg`, same triad as §2, uppercase (`APPROVE`, `ESCALATE`, `REJECT`). Shows rule count on the right in Mono: `REJECT · 3 RULES`.

**RAG Compliance Evidence chip** — provenance of any AI-assisted claim:

```
[ⓘ RAG] SOP-NET-0142 §3.2  · sim 0.87  · 2023-11  ▸
```

- Info triad outline chip; source ID in Mono, section in UI, similarity score in Mono (tabular).
- Similarity bands (text weight only, not new colors): ≥0.80 normal, 0.60–0.79 `--ac-text-2`, <0.60 shown with Neutral triad and label `LOW CONFIDENCE`.
- Expanding (`▸`) reveals the retrieved passage in a quote block: 2px left rule `--ac-border-strong`, Mono 12px, `bg-sunken`, with the matched terms marked with `<mark>` (`#FEF08A`, no radius).
- Any claim with **no** retrieved evidence is labeled `UNSUPPORTED` (Warning triad). Never show model prose without a source chip or this label.

### 4.2 Code / Log Viewers

Container: `bg-panel`, 1px `--ac-border`, 4px radius; header bar 32px `bg-sunken` (filename in Mono, language tag badge, copy / wrap / download icon buttons right-aligned). Body Mono 12/18, tab size 4, horizontal scroll (no wrap by default; wrap is a toggle).

Gutter: 48px wide, `bg-sunken`, 1px right border, line numbers Mono 11px `--ac-text-3`, right-aligned, `user-select: none`. Line hover highlights the line `#F6F8FA`; clicking a line number sets a permalink anchor (`#L42`) with `#FFF8C5` background.

**Syntax theme — "AutoCAB Light"** (GitHub Light–derived, all ≥ 4.5:1 on white):

| Token | Hex | Examples |
|---|---|---|
| Base text | `#1F2328` | identifiers |
| Comment | `#6E7781` *(italic)* | `# rollback step` |
| Keyword / command verb | `#CF222E` | `set`, `commit`, `configure`, `no` |
| String / quoted literal | `#0A3069` | `"BGP-PEER-A"` |
| Number / IP / VLAN | `#0550AE` | `10.0.0.1/31`, `4094` |
| Function / subcommand | `#8250DF` | `show`, `rollback` |
| Variable / placeholder | `#953800` | `${DEVICE}`, `{{vlan_id}}` |
| Constant / enum | `#0550AE` *(600)* | `UP`, `ACTIVE` |
| Operator / punctuation | `#57606A` | `=`, `{}`, `\|` |
| Section / hostname header | `#116329` *(600)* | `[edge-sw-01]` |

**Line states** (full-width row backgrounds; each also gets a gutter marker so it is not color-only):

| State | Row bg | Gutter bg | Left rule (3px) | Gutter glyph | Inline range |
|---|---|---|---|---|---|
| **Syntax error** | `#FFEBE9` | `#FFD7D5` | `#CF222E` | `⛔` / `E` | wavy underline `#CF222E` 1.5px under offending token |
| **Linter warning** | `#FFF8C5` | `#FAE17D` | `#BF8700` | `◆` / `W` | wavy underline `#BF8700` |
| **Linter info** | `#DDF4FF` | `#B6E3FF` | `#0969DA` | `ⓘ` / `I` | dotted underline `#0969DA` |
| **Current / focused** | `#FFF8C5` | `#FAE17D` | `#BF8700` | — | — |

Deep Linter message dock (below the code, or right column): one row per finding —
`[E] L42:18  MOP-SYN-007  Unterminated quote in 'set description'` — severity badge, `L:C` in Mono link style (click jumps + flashes the line for 600ms), rule ID in Mono `--ac-text-2`, message in UI 12px. Group by severity, errors first; header shows counts `2 ERR · 5 WARN · 1 INFO`.

**Diff comparison** (unified default, side-by-side toggle; used for MOP revisions and config before/after):

| Element | Added | Removed | Changed-context / hunk |
|---|---|---|---|
| Row bg | `#DAFBE1` | `#FFEBE9` | — |
| Gutter bg | `#ACEEBB` | `#FFCECB` | `#DDF4FF` |
| Word-level highlight | `#ABF2BC` | `#FFC1BA` | — |
| Sign column | `+` in `#116329` | `−` in `#82071E` | — |
| Hunk header `@@ … @@` | — | — | row `#DDF4FF`, text `#0550AE`, Mono |

Rules: syntax highlighting stays on inside diffs (do not flatten to monochrome). Sign column (`+`/`−`) is mandatory so diffs read in grayscale. Unchanged runs > 6 lines collapse into an expandable `⋯ 24 unchanged lines` bar (`bg-sunken`, Mono 11px). Side-by-side uses a 1px `--ac-border` center divider and synchronized scrolling. Rollback pairing view aligns each forward step with its inverse step on the same row; unmatched steps get a Critical left rule.

Plain log/stream viewer: same container, no syntax theme beyond: timestamp `#6E7781`, level tokens `ERROR #CF222E / WARN #9A6700 / INFO #0550AE / DEBUG #6E7781`, ANSI colors remapped to this palette (never raw terminal neon).

### 4.3 Graph Containers (Cytoscape)

**Canvas**

```css
.ac-graph {
  background-color: #F8FAFC;
  background-image: radial-gradient(#CBD5E1 1px, transparent 1px);
  background-size: 16px 16px;           /* subtle dot grid */
  border: 1px solid var(--ac-border);
  border-radius: 4px;
}
```

The dot grid should scale with zoom only in steps (8/16/32px) via the zoom handler; keep dot color constant. Toolbar (zoom, fit, layout, export) = 28px white buttons with 1px border, docked top-right inside the canvas, 8px inset. Legend docked bottom-left, white panel with 1px border, Mono 11px.

**Nodes** — flat, outlined, never filled with saturated color:

| Type | Shape | Default |
|---|---|---|
| Device / router | round-rectangle | white fill, 1.5px `#94A3B8` border |
| Interface / link endpoint | ellipse (smaller) | white fill, 1.5px `#94A3B8` |
| Service / circuit | diamond | white fill, 1.5px `#94A3B8` |
| Site / region (compound) | rectangle | `#F1F5F9` fill, 1px dashed `#CBD5E1`, label top-left |

Shape encodes **type**; border/fill encode **state**. Label: Mono 11px, `#0F172A`, centered below small nodes / inside large ones, text background `#F8FAFC` with 2px padding at 85% opacity so edges never strike through labels.

**State encoding**

| State | Border | Fill | Extra |
|---|---|---|---|
| Change target (the CR's devices) | 2px `#1D4ED8` | `#EFF6FF` | `TARGET` corner tag |
| Blast: Critical | 2px `#DC2626` | `#FEF2F2` | ⛔ badge at top-right |
| Blast: High | 2px `#EA580C` | `#FFF7ED` | ▲ badge |
| Blast: Warning / quorum conflict | 2px `#D97706` | `#FFFBEB` | ◆ badge |
| Blast: Low / safe | 1.5px `#16A34A` | `#F0FDF4` | — |
| Unknown / unmodeled | 1.5px dashed `#94A3B8` | `#F8FAFC` | — |
| Hover | border → `#475569` | unchanged | cursor pointer; tooltip after 300ms |
| Selected | 2px `#0F172A` + 3px outer ring `rgba(37,99,235,.25)` | unchanged | — |

**Edges:** 1px `#94A3B8`, `bezier` or `taxi` (prefer `taxi` for topology), arrowhead small triangle, no glow. Edge labels Mono 10px `#475569` on `#F8FAFC` text-background. Impacted edges take the severity `solid` color at 1.5px; failed/down links use dashed `#DC2626`. Edge width never exceeds 3px.

**Focused Breadcrumb Subgraph** — the "follow the propagation path" mode:

1. A **breadcrumb bar** (32px, white, 1px bottom border, Mono 12px) docks to the canvas top: `edge-sw-01 › agg-rtr-03 › core-rtr-01 › SVC-VPN-221` — each crumb is a node chip colored by its state border; click a crumb to recenter; `Esc` / "Clear focus" exits.
2. Nodes/edges **on** the path: full opacity; path edges 2px `#1D4ED8` with directional arrowheads; path nodes get a 2px `#1D4ED8` ring *in addition to* their severity border (severity color retained).
3. Direct neighbors (1 hop off-path): opacity 0.55, edges `#CBD5E1`.
4. Everything else: opacity **0.15**, labels hidden, non-interactive (`events: no`). Do **not** blur or hide — spatial context must survive.
5. Transitions: 120ms linear opacity only. No bounce, no animated flow dots (a static arrowhead is enough; honor `prefers-reduced-motion`).
6. The current focus node is marked with the Selected style and the sticky label shows hop distance: `HOP 2 / 4`.

Reference stylesheet shape (for later implementation):

```js
[
  { selector: 'node', style: {
      'background-color': '#FFFFFF', 'border-width': 1.5, 'border-color': '#94A3B8',
      'label': 'data(label)', 'font-family': 'JetBrains Mono', 'font-size': 11,
      'color': '#0F172A', 'text-background-color': '#F8FAFC',
      'text-background-opacity': .85, 'text-background-padding': 2 } },
  { selector: 'node.target',   style: { 'border-color': '#1D4ED8', 'border-width': 2, 'background-color': '#EFF6FF' } },
  { selector: 'node.critical', style: { 'border-color': '#DC2626', 'border-width': 2, 'background-color': '#FEF2F2' } },
  { selector: 'node.high',     style: { 'border-color': '#EA580C', 'border-width': 2, 'background-color': '#FFF7ED' } },
  { selector: 'node.warning',  style: { 'border-color': '#D97706', 'border-width': 2, 'background-color': '#FFFBEB' } },
  { selector: 'node.safe',     style: { 'border-color': '#16A34A', 'background-color': '#F0FDF4' } },
  { selector: 'edge', style: { 'width': 1, 'line-color': '#94A3B8', 'curve-style': 'taxi',
      'target-arrow-shape': 'triangle', 'target-arrow-color': '#94A3B8', 'arrow-scale': .7 } },
  { selector: '.faded',  style: { 'opacity': .15, 'events': 'no', 'label': '' } },
  { selector: 'edge.path', style: { 'width': 2, 'line-color': '#1D4ED8', 'target-arrow-color': '#1D4ED8' } },
  { selector: 'node.path', style: { 'underlay-color': '#2563EB', 'underlay-opacity': .25, 'underlay-padding': 3 } }
]
```

### 4.4 Data Tables (rule-based matching)

Used for rule hits, device lists, conflict lists, evidence lists.

| Property | Spec |
|---|---|
| Container | white, 1px `--ac-border`, 4px radius, overflow hidden |
| Header | 28px, `bg-sunken`, 1px bottom `--ac-border-strong`, label style (11px/600 uppercase), sticky, sort glyph at right |
| Row | **28px** compact (default) / 32px comfortable; 1px bottom `--ac-border`; cell padding 0 8px |
| Zebra | Optional toggle, odd rows `#F8FAFC`; **on by default** for tables > 15 rows |
| Vertical rules | 1px `--ac-border` between columns **only** in matching/comparison tables (so cells align visually); otherwise none |
| Hover | row `--ac-bg-hover`; selected row `--ac-bg-selected` + 2px `--ac-primary` left rule |
| Cell content | text UI 13px; IDs/hosts/values Mono 12px; numerics right-aligned tabular; badges 20px |
| Row status | 3px left rule in status `solid` (not a full-row fill) + badge in a dedicated "Result" column |
| Empty | single row, centered `--ac-text-2`: *"No rules matched this CR."* + secondary action; no illustrations |
| Footer | 28px, count `1–25 of 312`, page-size select, Mono counts |

**Rule-matching table layout** (canonical):

| RULE ID | CONDITION (field op value) | OBSERVED | EVIDENCE | RESULT |
|---|---|---|---|---|
| `R-ROLLBACK-01` | `rollback_pairs == steps` | `11 / 14` | MOP L38–52 | `⛔ FAIL` |
| `R-IMPACT-02` | `impact_pct <= 10` | `6.2` | graph · 38 nodes | `✓ PASS` |
| `R-WINDOW-07` | `window ∩ freeze == ∅` | `overlap 1` | calendar | `◆ CONFLICT` |

- Condition cells render operators and fields in the syntax-theme colors (§4.2) so rules read like code.
- "Observed" values that violate the rule use `--critical-fg` weight 600; passing values stay `--ac-text`.
- Result column is fixed-width (112px), right of Evidence, and sortable by severity order (§2), not alphabetically.
- Row click opens a right-side detail drawer (480px, white, 1px left border, no scrim shadow beyond a `rgba(15,23,42,.08)` overlay).
- Filters sit in a 40px toolbar above the table: search (Mono placeholder), status multi-select chips, density toggle.

---

## 5. Form Controls & Interaction

| Element | Spec |
|---|---|
| Input / select | 28px, white, 1px `--ac-border-strong`, 3px radius, 8px padding; focus: border `--ac-primary` + 2px ring `rgba(37,99,235,.25)`; error: border `#DC2626` + critical helper text with icon |
| Button primary | `#1D4ED8` fill, white text, 28px, 3px radius, no shadow; hover `#1E40AF` |
| Button secondary | white, 1px `--ac-border-strong`, `--ac-text`; hover `--ac-bg-hover` |
| Button disabled | `#F1F5F9` fill, `#94A3B8` text, no border change; always paired with an explanatory tooltip when blocking an action |
| Tabs | 36px, underline style (2px `--ac-primary`), no pills |
| Tooltip | `#0F172A` fill, white 12px text, 3px radius, 300ms delay, max 320px |
| Modal / popover | white, 1px `--ac-border`, 6px radius, the **only** place a shadow is allowed: `0 8px 24px rgba(15,23,42,.12)` |
| Toast | white, 1px border, 3px status left rule, bottom-right, 5s (errors persist) |
| Keyboard | Every interactive element focusable; focus ring `2px --ac-focus-ring` offset 1px; table rows `↑/↓`, drawer `Esc`, graph `Esc` exits focus mode |
| Motion | ≤ 120ms, opacity/position only; disabled under `prefers-reduced-motion` |

---

## 6. Layout

- **Shell:** 48px top bar (white, 1px bottom border) · 56px or 220px collapsible left nav (`#F8FAFC`, 1px right border) · content on `--ac-bg-app`.
- **CAB Studio review layout (≥1440px):** 3 columns — CR list/queue 320px · main review (flex) · evidence/graph drawer 480px. Gate Strip sticky under the header.
- **Breakpoints:** 1280 min supported (NOC wall + laptop); below 1280 the evidence drawer overlays instead of docking.
- **Print/export:** the same tokens; backgrounds forced white, status uses glyph + text so a monochrome printout of a CAB packet remains valid.

---

## 7. Token Block (copy-ready, for later implementation)

```css
:root {
  /* neutrals */
  --ac-bg-app:#F1F5F9; --ac-bg-sunken:#F8FAFC; --ac-bg-panel:#FFFFFF;
  --ac-bg-hover:#F1F5F9; --ac-bg-selected:#EFF6FF;
  --ac-border:#E2E8F0; --ac-border-strong:#CBD5E1;
  --ac-text:#0F172A; --ac-text-2:#475569; --ac-text-3:#64748B; --ac-text-disabled:#94A3B8;
  /* interactive */
  --ac-primary:#1D4ED8; --ac-primary-hover:#1E40AF; --ac-focus-ring:#2563EB;
  /* status triads */
  --critical-fg:#991B1B; --critical-bg:#FEF2F2; --critical-bd:#FCA5A5; --critical-solid:#DC2626;
  --high-fg:#9A3412;     --high-bg:#FFF7ED;     --high-bd:#FDBA74;     --high-solid:#EA580C;
  --warning-fg:#854D0E;  --warning-bg:#FFFBEB;  --warning-bd:#FCD34D;  --warning-solid:#D97706;
  --safe-fg:#166534;     --safe-bg:#F0FDF4;     --safe-bd:#86EFAC;     --safe-solid:#16A34A;
  --info-fg:#1E40AF;     --info-bg:#EFF6FF;     --info-bd:#93C5FD;     --info-solid:#2563EB;
  --neutral-fg:#475569;  --neutral-bg:#F1F5F9;  --neutral-bd:#CBD5E1;  --neutral-solid:#94A3B8;
  /* type */
  --ac-font-ui:"Inter",system-ui,sans-serif;
  --ac-font-mono:"JetBrains Mono",ui-monospace,Menlo,Consolas,monospace;
  --ac-fs-body:13px; --ac-fs-dense:12px; --ac-fs-label:11px; --ac-fs-code:12px;
  /* shape & space */
  --ac-radius-sm:2px; --ac-radius:4px; --ac-radius-lg:6px;
  --ac-sp-1:4px; --ac-sp-2:8px; --ac-sp-3:12px; --ac-sp-4:16px; --ac-sp-6:24px;
  --ac-row-h:28px; --ac-control-h:28px;
}
```

---

## 8. Compliance Checklist (use in PR review)

- [ ] No hex literals in component CSS — only `--ac-*` / status tokens.
- [ ] Panels use 1px border; no `box-shadow` outside modal/popover.
- [ ] Every status shows color **and** glyph **and** text.
- [ ] Quorum conflict is Warning (amber), not Critical, unless it blocks a hard gate.
- [ ] All MOP/VIPA/linter/ID/host/IP text is Mono with `tabular-nums` and ligatures off.
- [ ] Text/background contrast ≥ 4.5:1 (7:1 for status badges).
- [ ] Syntax-error and diff rows have a gutter marker and sign column (grayscale-readable).
- [ ] Graph: shape = type, border/fill = state; path focus fades others to 0.15 rather than hiding.
- [ ] AI-derived claims carry a RAG source chip or an `UNSUPPORTED` label.
- [ ] No decoration from the ban list in §0.

---

## 9. Out of Scope (this document)

- Refactoring `app/static/cab/saas_theme.css`, `review.css`, `app.js`, or any existing markup.
- Dark theme (can be derived later by inverting the neutral scale and re-validating the status triads).
- Icon set selection and font self-hosting pipeline.
