# Design: DataFinder

The catalog, detail and comparison screens share Almanac’s slate paper,
blue-black ink, ruled rows and restrained magenta. The wordmark and existing
system sans stack stay in place. Body and labels use the same family for a
compact app. Monospace is reserved for identifiers, code and tabular values.

## Evidence

Show provider-reported access, declared license evidence and measured scope
as separate fields. Use explicit unknowns and keep file and dataset units
separate. Use ruled lists and tables. Collapse advanced filters with a native
disclosure. On narrow screens, a comparison row has one field name above
two values in the same record order.

## Controls

Keep actions square, with magenta for the primary action and visible keyboard
focus. Keep advanced controls subordinate and preserve URL-backed state.
Motion is limited to press feedback with a reduced-motion fallback.

## Exports

Palette and type scale live in `frontend/app/tokens.css`. The shell and screen
layouts use `frontend/app/globals.css`.
