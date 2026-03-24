# NeuralSearch Design Tokens

> Selected: 2026-03-24 | Inspiration: colorhunt.co deep space palettes + VS Code dark themes
> This is DESIGN LAW — all UI surfaces must use these tokens exactly.

---

## Color Palette

### Core Brand Colors
| Token | Hex | Usage |
|---|---|---|
| `--ns-primary` | `#7B6AF7` | Main CTA buttons, active states, links, logo |
| `--ns-primary-dim` | `#5B4CD9` | Hover state for primary |
| `--ns-primary-glow` | `rgba(123,106,247,0.25)` | Glow effects, focus rings |
| `--ns-accent` | `#22D3EE` | Search match highlights, badges, icons |
| `--ns-accent-dim` | `#0EA5E9` | Hover for accent |

### Backgrounds
| Token | Hex | Usage |
|---|---|---|
| `--ns-bg` | `#0A0C14` | Page background |
| `--ns-bg-alt` | `#0F1221` | Slightly elevated areas |
| `--ns-surface` | `#161929` | Cards, panels, modals |
| `--ns-surface-high` | `#1E2340` | Elevated cards, dropdown menus |
| `--ns-surface-border` | `#252A52` | Card borders, dividers |
| `--ns-code-bg` | `#0D0F1C` | Code block background |

### Text
| Token | Hex | Usage |
|---|---|---|
| `--ns-text` | `#E8EEFF` | Primary body text |
| `--ns-text-secondary` | `#9BA5CC` | Secondary labels, descriptions |
| `--ns-text-muted` | `#6B7BA4` | Placeholder text, metadata |
| `--ns-text-code` | `#CBE0FF` | Inline code text |

### Semantic States
| Token | Hex | Usage |
|---|---|---|
| `--ns-success` | `#22C55E` | Indexed status, passing tests |
| `--ns-success-bg` | `rgba(34,197,94,0.12)` | Success badge background |
| `--ns-warning` | `#F59E0B` | Indexing in progress, warnings |
| `--ns-warning-bg` | `rgba(245,158,11,0.12)` | Warning badge background |
| `--ns-error` | `#EF4444` | Error states, failed indexing |
| `--ns-error-bg` | `rgba(239,68,68,0.12)` | Error badge background |

### Light Mode Overrides
| Token | Light Value |
|---|---|
| `--ns-bg` | `#F4F5FF` |
| `--ns-bg-alt` | `#EAEBFF` |
| `--ns-surface` | `#FFFFFF` |
| `--ns-surface-high` | `#F0F1FF` |
| `--ns-surface-border` | `#D4D6F0` |
| `--ns-text` | `#0F1030` |
| `--ns-text-secondary` | `#4A5380` |
| `--ns-text-muted` | `#8890BB` |
| `--ns-code-bg` | `#1E2040` |
| `--ns-text-code` | `#CBE0FF` |

---

## Typography

### Font Families
| Role | Font | Fallback | Usage |
|---|---|---|---|
| Display | Space Grotesk | system-ui, sans-serif | Headings, logo, large UI text |
| UI | Inter | system-ui, sans-serif | Body, labels, buttons, nav |
| Monospace | JetBrains Mono | 'Fira Code', monospace | All code snippets, file paths |

### Type Scale
| Token | Size | Weight | Line Height | Usage |
|---|---|---|---|---|
| `--ns-h1` | 48px / 3rem | 700 | 1.1 | Hero headings |
| `--ns-h2` | 36px / 2.25rem | 700 | 1.15 | Section headings |
| `--ns-h3` | 28px / 1.75rem | 600 | 1.25 | Card titles |
| `--ns-h4` | 22px / 1.375rem | 600 | 1.3 | Sub-headings |
| `--ns-body-lg` | 18px / 1.125rem | 400 | 1.65 | Lead paragraphs |
| `--ns-body` | 16px / 1rem | 400 | 1.6 | Body text |
| `--ns-body-sm` | 14px / 0.875rem | 400 | 1.5 | Secondary text, labels |
| `--ns-caption` | 12px / 0.75rem | 400 | 1.4 | Metadata, timestamps |
| `--ns-code` | 14px / 0.875rem | 400 | 1.6 | Code in blocks |
| `--ns-code-sm` | 12px / 0.75rem | 400 | 1.5 | Inline code |

---

## Spacing Scale (8px base)
| Token | Value |
|---|---|
| `--ns-space-1` | 4px |
| `--ns-space-2` | 8px |
| `--ns-space-3` | 12px |
| `--ns-space-4` | 16px |
| `--ns-space-5` | 24px |
| `--ns-space-6` | 32px |
| `--ns-space-7` | 48px |
| `--ns-space-8` | 64px |
| `--ns-space-9` | 96px |

---

## Border Radius
| Token | Value | Usage |
|---|---|---|
| `--ns-radius-sm` | 4px | Tags, badges |
| `--ns-radius` | 8px | Inputs, buttons |
| `--ns-radius-md` | 12px | Cards |
| `--ns-radius-lg` | 16px | Panels, modals |
| `--ns-radius-xl` | 24px | Large containers |

---

## Shadows
| Token | Value | Usage |
|---|---|---|
| `--ns-shadow-sm` | `0 1px 3px rgba(0,0,0,0.4)` | Subtle elevation |
| `--ns-shadow` | `0 4px 16px rgba(0,0,0,0.5)` | Cards |
| `--ns-shadow-lg` | `0 8px 40px rgba(0,0,0,0.6)` | Modals, dropdowns |
| `--ns-shadow-glow` | `0 0 24px rgba(123,106,247,0.3)` | Primary element glow |
| `--ns-shadow-accent` | `0 0 20px rgba(34,211,238,0.25)` | Accent highlight glow |
