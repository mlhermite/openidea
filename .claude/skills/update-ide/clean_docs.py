#!/usr/bin/env python3
"""Removes links to the original project (repository, website, chat, sponsor) from the documentation.

sync.py runs it on every new upstream version, so the docs need no commit that would conflict.
A link becomes its text. Where the text makes no sense without the link, a rule below rewrites it.
Exit status 1 when a link is left: add a rule for it.

  clean_docs.py [--check]    --check only reports
"""
import re
import subprocess
import sys
import unicodedata

ORIGINAL = r"(?:github\.com/l0ng-ai|cnb\.cool/l0ng-ai|openidea\.sh|hualong-ai\.com|discord\.gg/AsZqMgxZm)"
URL = rf"https?://[^\s)\]>\"'`]*{ORIGINAL}[^\s)\]>\"'`]*"
LEFT = re.compile(rf"{URL}|[\w.+-]+@openidea\.sh|\bopenidea\.sh\b|hualong", re.I)

# The files these rules apply to. README.md and SECURITY.md are the fork's own.
FILES = ["*.md", "*.mdx", "docs/docs.json", "docs/*.jsx", ":(exclude)README.md", ":(exclude)SECURITY.md",
         ":(exclude).claude", ":(exclude,glob)**/fixtures/**"]

RULES = [(re.compile(pattern, re.S | re.M), text) for pattern, text in [
    # Home page: the sponsor, the link to the repository, the download buttons.
    (r"<section id=\"sponsors\".*?</section>\n\n?", ""),
    (rf"<a className=\"oi-pill\" href=\"{URL}\">(.*?)\n *<span className=\"oi-pill-arrow\">.*?</span>(\s*)</a>",
     r'<span className="oi-pill">\1\2</span>'),
    (rf"^ *<a className=\"oi-btn[^>]*href=\"{URL}\"[^>]*>.*?</a>\n", ""),
    # Reporting a vulnerability: the fork has its own SECURITY.md.
    (r"(^## Reporting a vulnerability\n\n).*?(?=^## )", r"\1See `SECURITY.md` in the repository.\n\n"),
    (r"(^## 报告漏洞\n\n).*?(?=^## )", r"\1见仓库中的 `SECURITY.md`。\n\n"),
    # Navigation and footer of the site.
    (rf",\s*\{{\s*\"label\": \"[^\"]*\",\s*\"href\": \"{URL}\"\s*\}}", ""),
    (rf",\s*\"primary\": \{{[^{{}}]*{URL}[^{{}}]*\}}", ""),
    (rf",\s*\"footer\": \{{\s*\"socials\": \{{[^{{}}]*{URL}[^{{}}]*\}}\s*\}}", ""),
    # Lines that are nothing but the link or an invitation to follow it.
    (rf"^\[(?:Release notes|发布说明)\]\({URL}\)\n\n?", ""),
    (r"^[^\n]*\]\(https://discord\.gg/AsZqMgxZm\)[^\n]*\n?", ""),
    (r"(?:Questions and requests: |有问题或请求请联系：)[\w.+-]+@openidea\.sh[.。] ?", ""),
    (r"^(?:To object to a decision: |对处理结果有异议，请联系：)[\w.+-]+@openidea\.sh[.。]\n?", ""),
    # Commands and code.
    (rf"git clone {URL}", "git clone <repository URL>"),
    (rf"cargo install --locked --git {URL} ide-host --bin openidea-plugin\n(?:# in a checkout[^\n]*\n)?",
     "cargo install --locked --path crates/ide-host --bin openidea-plugin   # in a checkout of this repository\n"),
    (r"This builds the tool from the `main` branch\. To match a released IDE,[^\n]*",
     "This builds the tool from the version you have checked out."),
    (r"这会从 `main` 分支构建工具。[^\n]*", "这会从当前检出的版本构建工具。"),
    (rf"git = \"{URL}\"", 'git = "…"'),
    (r"points at this repository at the tool's release tag", "points at the original repository at the tool's release tag"),
    (r"SDK 依赖指向本仓库中", "SDK 依赖指向原仓库中"),
    (rf"{URL}/plugins-index\.json", "other/index.json"),
    (r"https://github\.com/l0ng-ai/openidea-unity\.git#stable", "<git URL of the openidea-unity package>#stable"),
    (rf"(\| `REPO_URL` *\| )`{URL}`", r"\1_(in docker-compose.yml)_"),
    (r"The openidea\.sh docs site", "The docs site"),
    # Everything else: the link goes, its text stays.
    (rf"(?<!!)\[((?:[^\[\]]|\[[^\]]*\])*)\]\(<?{URL}>?(?:\s+\"[^\"]*\")?\)", r"\1"),
    (rf"<a href=\"{URL}\"[^>]*>(.*?)</a>", r"\1"),
    # Lines that were broken because of the long links, joined as the formatter does.
    (r"(`sdk/rust/openidea-plugin`\), and the table)\n +(mapping )", r"\1 \2"),
    (r"(（`sdk/rust/openidea-plugin`），以及)\n +([^\n]*对应到)\n +", r"\1 \2 "),
    (r"(See GitHub Releases for each version's)\n +(changes\.)", r"\1 \2"),
]]


def width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def cells(row):
    return [c.strip() for c in re.split(r"(?<!\\)\|", row.strip())[1:-1]]


def align(text):
    """Pads the columns of every Markdown table as the project's formatter does."""
    out, table = [], []

    def flush():
        rows = [cells(r) for r in table]
        if len(rows) > 1 and all(re.fullmatch(r":?-+:?", c) for c in rows[1]) and len({len(r) for r in rows}) == 1:
            indent = table[0][:len(table[0]) - len(table[0].lstrip())]
            widths = [max(3, *(width(r[i]) for r in rows[:1] + rows[2:])) for i in range(len(rows[0]))]
            for number, row in enumerate(rows):
                padded = [("-" * w if number == 1 else c + " " * (w - width(c))) for c, w in zip(row, widths, strict=True)]
                out.append(indent + "| " + " | ".join(padded) + " |")
        else:
            out.extend(table)
        table.clear()

    fenced = False
    for line in text.split("\n"):
        fenced ^= line.lstrip().startswith("```")
        if not fenced and line.lstrip().startswith("|") and line.rstrip().endswith("|"):
            table.append(line)
        else:
            flush()
            out.append(line)
    flush()
    return "\n".join(out)


def clean(text):
    result = text
    for pattern, replacement in RULES:
        result = pattern.sub(replacement, result)
    if result != text:
        # A removed paragraph leaves its blank lines.
        result = re.sub(r"\n{3,}", "\n\n", result).rstrip("\n") + "\n"
    return result


def main():
    names = subprocess.run(["git", "ls-files", "--", *FILES], text=True, capture_output=True, check=True).stdout.split("\n")
    changed, left = 0, []
    for name in filter(None, names):
        with open(name, encoding="utf8", newline="") as file:
            before = file.read()
        after = clean(before) if "--check" not in sys.argv else before
        if len(after) < 0.7 * len(before):
            sys.exit(f"{name}: a rule removed {100 - 100 * len(after) // len(before)}% of the file. Nothing written to it.")
        if after != before:
            # Only a file whose tables were aligned is aligned again.
            if align(before) == before:
                after = align(after)
            with open(name, "w", encoding="utf8", newline="") as file:
                file.write(after)
            changed += 1
        left += [f"{name}:{n}: {line.strip()[:160]}" for n, line in enumerate(after.split("\n"), 1) if LEFT.search(line)]
    if "--check" not in sys.argv:
        print(f"docs: links removed in {changed} files")
    if left:
        print("Links to the original project are left:\n  " + "\n  ".join(left))
        sys.exit(1)


if __name__ == "__main__":
    main()
