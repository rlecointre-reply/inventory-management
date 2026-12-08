#!/usr/bin/env python3
"""Cheap first pass over Vue SFCs: sizes and mechanical smells.

Usage: scan.py <file-or-dir>...
Output is a lead list for a human/LLM to confirm, not a set of verdicts.
"""
import re
import sys
from collections import defaultdict
from pathlib import Path


def sections(text):
    """Return (template, script, style) bodies; empty string if absent."""
    def grab(tag):
        m = re.search(rf"<{tag}\b[^>]*>(.*)</{tag}>", text, re.S)
        return m.group(1) if m else ""
    return grab("template"), grab("script"), grab("style")


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def main(paths):
    files = []
    for p in map(Path, paths):
        files += sorted(p.rglob("*.vue")) if p.is_dir() else [p]
    if not files:
        print("no .vue files found")
        return 1

    rule_index = defaultdict(list)  # normalized CSS rule -> files, to spot copy-pasted styles
    print(f"{'file':55} {'tmpl':>5} {'script':>6} {'style':>5}")
    findings = []
    for f in files:
        text = f.read_text(encoding="utf-8")
        tmpl, script, style = sections(text)
        t_off = text.find(tmpl) if tmpl else 0  # template offset, so reported line numbers are file-relative
        count = lambda s: len(s.strip().splitlines()) if s.strip() else 0
        print(f"{str(f):55} {count(tmpl):>5} {count(script):>6} {count(style):>5}")
        if count(tmpl) > 100 or count(script) > 150:
            findings.append(f"{f}: large component (template {count(tmpl)} / script {count(script)} lines), consider splitting")

        # v-for using the index as key: only a problem when the list can change order
        for m in re.finditer(r'v-for="\(\s*\w+\s*,\s*(\w+)\s*\)[^"]*"[^>]*?:key="\1"', tmpl):
            findings.append(f"{f}:{line_of(text, t_off + m.start())}: v-for keyed by index")
        # filter/sort/reduce inside mustache or bindings recompute on every render
        for m in re.finditer(r"\.(filter|sort|reduce|map)\(", tmpl):
            findings.append(f"{f}:{line_of(text, t_off + m.start())}: .{m.group(1)}() in template, move to computed")
        if re.search(r"\bv-if\b[^>]*\bv-for\b|\bv-for\b[^>]*\bv-if\b", tmpl):
            findings.append(f"{f}: v-if and v-for on the same element")
        if "export default" in script and "setup(" not in script and "<script setup" not in text:
            findings.append(f"{f}: Options API only; project convention is Composition API")

        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", style):
            sel = " ".join(m.group(1).split())
            body = " ".join(m.group(2).split())
            if body:
                rule_index[(sel, body)].append(str(f))

    dup = {k: v for k, v in rule_index.items() if len(set(v)) > 1}
    if dup:
        files_by_count = defaultdict(int)
        for v in dup.values():
            for name in set(v):
                files_by_count[name] += 1
        print("\nCSS rules copy-pasted across files (identical selector and body):")
        for name, n in sorted(files_by_count.items(), key=lambda kv: -kv[1]):
            print(f"  {n:>3} shared rules in {name}")
        print(f"  ({len(dup)} distinct duplicated rules; shared component/stylesheet candidate)")

    print("\nLeads:")
    print("\n".join(f"  {x}" for x in findings) or "  none")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) if len(sys.argv) > 1 else print(__doc__) or 1)
