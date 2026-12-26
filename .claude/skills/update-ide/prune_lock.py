#!/usr/bin/env python3
"""Drops packages from Cargo.lock that no workspace member needs any more.

After a dependency is removed from a Cargo.toml by hand, `cargo build --locked` refuses the lock
file. This does what cargo would, offline and without running cargo.

usage: prune_lock.py <removed package>...
"""
import re
import sys


def main(removed):
    text = open("Cargo.lock", encoding="utf8").read()
    head, *blocks = text.split("[[package]]\n")
    packages = []
    for block in blocks:
        deps = re.search(r"^dependencies = \[\n(.*?)^\]", block, re.S | re.M)
        packages.append({
            "name": re.search(r'^name = "(.+)"', block, re.M)[1],
            "version": re.search(r'^version = "(.+)"', block, re.M)[1],
            "local": not re.search(r"^source = ", block, re.M),
            "deps": re.findall(r'"(.+?)"', deps[1]) if deps else [],
            "block": block,
        })
    by_name = {}
    for p in packages:
        by_name.setdefault(p["name"], []).append(p)

    kept, queue = set(), [p for p in packages if p["local"] and p["name"] not in removed]
    while queue:
        p = queue.pop()
        if (p["name"], p["version"]) in kept:
            continue
        kept.add((p["name"], p["version"]))
        for dep in p["deps"]:
            name, *version = dep.split(" ")
            if name not in removed:
                queue += [q for q in by_name[name] if not version or q["version"] == version[0]]

    left = {}
    for name, _ in kept:
        left[name] = left.get(name, 0) + 1
    out = []
    for p in packages:
        if (p["name"], p["version"]) not in kept:
            print("dropped", p["name"], p["version"])
            continue
        lines = []
        for line in p["block"].splitlines(keepends=True):
            dep = re.fullmatch(r' "(\S+)( \S+)?(?: \(.+\))?",\n', line)
            if dep and dep[1] in removed:
                continue
            # Cargo names a version only while several are locked.
            if dep and dep[2] and left[dep[1]] == 1:
                line = f' "{dep[1]}",\n'
            lines.append(line)
        out.append("".join(lines))
    open("Cargo.lock", "w", encoding="utf8").write(head + "".join("[[package]]\n" + b for b in out))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(set(sys.argv[1:]))
