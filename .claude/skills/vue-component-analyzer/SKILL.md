---
name: vue-component-analyzer
description: Analyze Vue 3 single-file components and suggest performance and code-reuse optimizations, as a prioritized report (no code changes). Use whenever the user asks to review, audit, optimize, refactor, simplify or find duplication in .vue files, components, views or modals, asks "why is this component slow / big / re-rendering", or wants to know what could be extracted into a component or composable, even if they never say "optimize".
---

# Vue component analyzer

Produce a prioritized report of performance and reuse opportunities for Vue 3 SFCs. The value is in findings the author can act on, so every suggestion needs evidence (file:line), the reason it matters, and a concrete fix. Do not edit code unless the user asks afterwards.

## Workflow

1. **Scope.** Use the files the user named; otherwise ask or default to `client/src/views` and `client/src/components`. Skip anything outside the Vue client.
2. **Get a cheap overview first.** Run `python3 .claude/skills/vue-component-analyzer/scripts/scan.py <paths...>`. It prints per-file size and mechanical smells (index keys, repeated style blocks, template function calls) so you know where to read closely instead of reading everything. Its output is a lead list, not a verdict: confirm each hit by reading the code before reporting it, because regexes can't see context (an index key on a static, never-reordered list is fine).
3. **Read the flagged files** and judge each candidate against the checklists below.
4. **Report** in the format at the bottom.

## Performance checklist

- **Method calls in the template** that compute derived data (`{{ format(x) }}` in a `v-for`, `items.filter(...)` inline): they rerun on every render. Cheap formatting is fine; filtering, sorting, or aggregating belongs in `computed`.
- **`v-for` keys:** `:key="index"` on lists that can be filtered, sorted or reordered makes Vue reuse the wrong DOM nodes. Static lists are fine. Suggest a stable id (`sku`, `id`, `month`).
- **`v-if` + `v-for` on the same element**, and `v-if` on large subtrees toggled often (suggest `v-show`) or never toggled (fine).
- **Watchers that refetch** on several sources separately (one request per change when they could be batched or debounced), and `watch` that could be `computed`.
- **Deep or large reactive state:** big API payloads in `ref` that are only read could be `shallowRef`; mutating nested objects fetched from the API in place.
- **Heavy modals/charts mounted eagerly.** Modals rendered with `v-if` are fine; components that are big, rarely opened, and imported statically could use `defineAsyncComponent`.
- **Repeated work in `setup`/`onMounted`:** sequential awaits that are independent (suggest `Promise.all`).
- **Large components** (rule of thumb: template >100 lines or script >150 lines): they re-render as a unit; splitting out list rows or panels limits the re-render blast radius.

## Reuse checklist

- **Duplicated blocks of CSS or markup across components** (e.g. identical modal overlay/header/footer styles). Propose a shared component with slots, or a shared stylesheet, and name which files collapse into it.
- **Repeated table/card/KPI markup** inside one view: propose a child component with props.
- **Duplicated logic in `setup`** (formatting, filtering, loading/error pattern repeated in several views): propose a composable in `src/composables/`, named `useX`, and sketch its return shape.
- **Duplicated API loading boilerplate** (`loading`/`error`/try-catch-finally): a `useAsyncData`-style composable.
- Prefer extracting only when the duplicate appears in 2+ places or a single block is clearly a separate concern. Say so when a duplicate is too small to be worth abstracting, since over-abstracting is its own cost.

## Project conventions to respect

If a `CLAUDE.md` exists in the client, its rules take precedence over this skill. In this repo that means: Composition API only (no mixing with Options API), unique ids for `v-for` keys, computed for derived data, loading/error states shown, comment non-obvious logic, and note that edits to `.vue` files are delegated to the `vue-expert` subagent.

## Report format

Start with a 2-3 line summary (files reviewed, biggest theme). Then findings, highest impact per effort first:

```
### [High|Medium|Low] <short title>  — <Performance|Reuse>
- Where: path/File.vue:123 (and path/Other.vue:45)
- Why it matters: <what goes wrong or what is duplicated, concretely>
- Fix: <specific change, with a 3-8 line sketch when it clarifies>
- Effort: S|M|L
```

Rate impact by user-visible or maintenance cost, not by how easy it is to spot. End with "Not worth changing" for things the scan flagged that you checked and dismissed, so the user doesn't re-investigate them. If you find nothing meaningful in a file, say so briefly rather than inventing findings.
