# The Java `top` fragment

## Problem

The Java guide documents a `top` fragment, and the model accepts one, but
`plcc-java-emit` never renders it. The block disappears with no error and an
exit status of 0. The guide also says `top` is for package declarations, which
cannot work: `Main` and the other generated classes are in the default
package, so `javac` cannot find a class that declares another one.

## Design

- `plcc-java-emit` renders a class's `top` fragments at the start of its file,
  before its `import` fragments, for concrete and abstract classes alike. A
  spec with no `top` fragment generates the same Java as before.
- The Java guide describes `top` as before the imports, for file header
  comments, and says package declarations are not supported.
- The emitter does not check for a `package` line; `javac` already fails on
  one.

**Tests.** Unit tests check that `top` comes before the `import` fragments in a
concrete class and in an abstract class.

## Approaches

- **Render it** (chosen). `top` keeps the same meaning in every target, and
  header comments get a natural place. Comments are the only useful thing Java
  allows there, so the hook does little that `import` could not.
- **Reject it for Java.** Also ends the silence, but makes Java the only target
  without `top`, and breaks specs that build today.

## Out of scope

Hooks that other targets accept but do not render.
