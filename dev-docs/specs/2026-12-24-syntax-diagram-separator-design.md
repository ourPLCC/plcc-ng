# Separators in syntax diagrams

## Problem

For `<List> **= <NUM> +COMMA`, `plcc-diagram-syntax` draws a `COMMA` after
every `NUM`, including the last. The language accepts nothing, `1`, and
`1,2,3`; the diagram accepts `1,2,3,` and rejects `1,2,3`, so it teaches the
wrong grammar.

## Design

The PlantUML emitter renders a `**=` rule with a separator as an optional
first item followed by repeated separator-and-item pairs:

```text
List = [ 'NUM', { 'COMMA', 'NUM' } ] ;
```

- **Items with several symbols** repeat whole:
  `[ 'NUM', Expr, { 'COMMA', 'NUM', Expr } ]`.
- **Beside an empty alternative**, the rule gets no second `[ ... ]`; it
  already matches nothing.
- **Beside other alternatives**, it is one choice among them:
  `[ 'NUM', { 'COMMA', 'NUM' } ] | 'X'`. With an empty alternative as well,
  the whole choice is wrapped in `[ ... ]`. That bypass is redundant but
  correct, and rules without a separator already get it.
- **Without a separator**, a rule still renders as `{ 'NUM' }`.

**Tests.** Unit tests pin the text emitted in each case above. A command test
runs the reported grammar through `plcc-spec` and the emitter. PlantUML
rendering needs the network, so it is checked by hand.

## Approaches

- **Optional first item, then pairs** (chosen). It shows the item twice, but
  matches the language exactly, and mirrors how the parser expands the rule.
- **`{ 'NUM', [ 'COMMA' ] }`.** Shorter, but accepts `1 2` and `1,`.
- **The separator on the loop's return path.** The classic railroad drawing,
  with the item shown once, but we know of no PlantUML EBNF notation for it.

## Out of scope

Removing the redundant bypass, and the diagram of any other kind of rule.
