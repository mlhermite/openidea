#!/usr/bin/env python3
"""Checks on the checked-out commit that everything this fork removed is still removed.

Reads the committed files; runs nothing of the project. Exit status 1 when a check fails.
"""
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sync import base_of, git, removed_pathspecs, run  # noqa: E402

failures = []


def check(name, passed, detail=""):
    print(("ok    " if passed else "FAIL  ") + name + (f"\n        {detail}" if detail and not passed else ""))
    if not passed:
        failures.append(name)


def text(path):
    result = run("show", f"HEAD:{path}", check=False, errors="replace")
    return result.stdout if result.returncode == 0 else ""


def matches(pattern, *pathspecs, fixed=True):
    flags = "-nIF" if fixed else "-nIE"
    return run("grep", flags, "-e", pattern, "HEAD", "--", *pathspecs, check=False, errors="replace").stdout.strip()


def has(path, *needles):
    missing = [n for n in needles if n not in text(path)]
    return not missing, f"{path} lacks {missing}"


def main():
    if git("status", "--porcelain"):
        sys.exit("The working tree has changes; this checks the commit. Commit them first.")
    ours = ":(exclude).claude/skills/update-ide"

    # README.md and the like: there is a version of our own.
    added = set(git("diff", "--name-only", "--diff-filter=AM", base_of("HEAD"), "HEAD").split("\n"))
    # ls-files knows the pathspecs' globs; the index is HEAD here.
    back = set(git("ls-files", "--", *removed_pathspecs()).split("\n")) - added - {""}
    check("removed files stay removed", not back, ", ".join(sorted(back)[:10]))
    left = matches("^(<<<<<<< |>>>>>>> )", ".", ours, fixed=False)
    check("no conflict markers", not left, left[:400])

    try:
        updater = json.loads(text("src-tauri/tauri.conf.json"))["plugins"]["updater"]
        check("the app updater has no endpoint", updater.get("endpoints") == [], str(updater.get("endpoints")))
    except (ValueError, KeyError) as error:
        check("the app updater has no endpoint", False, f"tauri.conf.json: {error!r}")

    always = r"fn background_requests_blocked\(&self\) -> bool \{\s*true\s*\}"
    check("background requests are blocked: backend", re.search(always, text("crates/ide-host/src/lib.rs")) is not None)
    check("background requests are blocked: language servers",
          *has("crates/ide-host/src/project.rs", "set_requests_blocked_hook(Box::new(|| true))"))
    front = text("src/platform/backgroundRequests.ts")
    check("background requests are blocked: frontend",
          re.search(r"backgroundRequestsBlocked\(\): boolean \{\s*return true;\s*\}", front) is not None)

    pair = text("crates/ide-pair/src/lib.rs")
    public = [w for w in ("presets::N0", "RelayMode::Default", "default_relay_mode", "RelayMode::Staging") if w in pair]
    check("pairing uses no public relay", bool(pair) and not public, str(public))
    check("pairing has no relay by default", *has("crates/ide-pair/src/lib.rs", "return RelayMode::Disabled"))
    address = matches("122.51.164.233", ".", ours)
    check("the hardcoded relay address is gone", not address, address[:400])

    quota = text("crates/ide-agent/src/quota/mod.rs")
    check("AI login files are not read for usage", bool(quota) and "http" not in quota and "mod account" not in quota)
    check("downloads send no GitHub login", *has("crates/ide-tools/src/process.rs", "gh: None,\n            explicit_github_token: None,\n            https_only: true"))
    check("nothing gives downloads a GitHub login", "with_gh_from" not in text("crates/ide-tools/src/process.rs"))

    check("language servers are kept offline", *has("crates/ide-lsp/src/lib.rs", "mod offline;", "offline::configure(&mut cfg);\n        cfg\n"))
    check("every offline rule is there", *has("crates/ide-lsp/src/offline.rs", *(f'"{s}" =>' for s in (
        "vscode-json-language-server", "yaml-language-server", "lemminx", "taplo", "helm-ls", "gopls",
        "typescript-language-server", "vtsls"))))
    names = matches(r'^name = "(vscode-json-language-server|yaml-language-server|lemminx|taplo|helm-ls|gopls|vtsls)"',
                    "languages", fixed=False)
    check("the language servers still have those names", len({n.split('"')[1] for n in names.split("\n") if n}) == 7, names[:400])

    check("GitHub comments load no images",
          *has("src/features/github/ui/Markdown.tsx", 'useMarkupHtml({ kind: "markdown", value: text })'))
    account = text("crates/ide-account/src/lib.rs")
    check("no OpenIDEA account server", bool(account) and "https://" not in account.split("mod tests")[0])

    bridge = matches("mcp.bridge", "*.rs", "*.toml", "*.lock", "*.json", ours, fixed=False)
    check("the debug bridge is gone", not bridge, bridge[:400])
    check("new agent tasks ask for approval",
          re.search(r"enum NewTaskApprovals \{[^}]*#\[default\]\s*Ask,", text("crates/ide-core/src/settings.rs")) is not None
          and "new_task_approvals: NewTaskApprovals::Ask," in text("crates/ide-core/src/settings.rs"))

    for package, entry in json.loads(text(".claude/skills/update-ide/reviewed-tools.json")).items():
        if "pinned-in" in entry:
            loose = matches(rf'"([^"]* )?{package}(@latest)?"', "crates/ide-tools/src/registry.rs", "languages", fixed=False)
            pinned, detail = has(entry["pinned-in"], f'"{package}@{entry["version"]}"')
            check(f"{package} is installed at the reviewed version", pinned and not loose, detail + " " + loose[:300])

    docs = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "clean_docs.py"),
                           "--check"], text=True, capture_output=True)
    check("the docs have no links to the original project", docs.returncode == 0, docs.stdout[:600] + docs.stderr[-300:])

    print(f"\n{len(failures)} failed" if failures else "\nAll removals hold.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
