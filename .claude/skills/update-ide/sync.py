#!/usr/bin/env python3
"""Moves this fork onto a newer upstream version. Runs git only: it never builds or runs the project.

  sync.py prepare [REF]  Fetch upstream (branch main, or the tag or commit REF) and build the new
                         base: that version minus removed-paths.txt. Nothing is written to disk.
  sync.py apply          Create an update branch on the new base and reapply our commits.
  sync.py continue       Go on after you solved a conflict and ran `git add` on its files.
  sync.py generate       Regenerate the pruned Cargo.lock and the docs without links to the original
                         project (apply does it unless a commit conflicts).
  sync.py finish         Run verify.py, keep the old main as a backup tag, move main.
  sync.py abort          Drop the update and go back to main.
"""
import os
import re
import subprocess
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
UPSTREAM = "https://github.com/l0ng-ai/openidea.git"
NEW_BASE = "refs/update-ide/base"
GENERATED = "Generated-By: sync.py"
# Dependencies our commits take out of a Cargo.toml; Cargo.lock is pruned to match.
REMOVED_CRATES = ["tauri-plugin-mcp-bridge"]
CO_AUTHOR = "Co-Authored-By: Claude <noreply@anthropic.com>"


def run(*args, check=True, **options):
    result = subprocess.run(["git", *args], text=True, capture_output=True, **options)
    if check and result.returncode:
        sys.exit(f"git {' '.join(args)}\n{result.stderr.strip()}")
    return result


def git(*args, **options):
    return run(*args, **options).stdout.strip()


def message_of(commit):
    return git("log", "-1", "--format=%B", commit)


def upstream_of(commit):
    """The upstream commit a removal commit was made from."""
    found = re.search(r"^Upstream-Commit: ([0-9a-f]{40})$", message_of(commit), re.M)
    return found and found[1]


def base_of(branch):
    """The removal commit `branch` is built on: its newest first-parent commit that names one."""
    for commit in git("rev-list", "--first-parent", "-n", "2000", branch).split():
        if upstream_of(commit):
            return commit
    sys.exit(f"{branch} has no commit with an 'Upstream-Commit:' line")


def removed_pathspecs():
    with open(os.path.join(HERE, "removed-paths.txt"), encoding="utf8") as file:
        return [line.strip() for line in file if line.strip() and not line.startswith("#")]


def require_clean():
    if git("status", "--porcelain"):
        sys.exit("The working tree has changes. Commit or stash them first.")


def fetch(ref):
    if "upstream" not in git("remote").split():
        git("remote", "add", "upstream", UPSTREAM)
    git("remote", "set-url", "--push", "upstream", "DISABLED")
    url = git("remote", "get-url", "upstream")
    if url != UPSTREAM:
        print(f"note: the upstream remote is {url}")
    git("fetch", "--no-tags", "upstream", "+refs/heads/main:refs/remotes/upstream/main")
    if ref is None:
        return git("rev-parse", "refs/remotes/upstream/main")
    if run("fetch", "--no-tags", "upstream", f"+refs/tags/{ref}:refs/update-ide/tag", check=False).returncode == 0:
        return git("rev-parse", "refs/update-ide/tag^{commit}")
    return git("rev-parse", "--verify", f"{ref}^{{commit}}")


def prepare(ref=None):
    require_clean()
    old_base = base_of("main")
    old, new = upstream_of(old_base), fetch(ref)
    if new == old:
        print("Already on this upstream version:", new)
        return
    if run("merge-base", "--is-ancestor", new, old, check=False).returncode == 0:
        sys.exit(f"{new[:10]} is older than the current version {old[:10]}.")

    git_dir = git("rev-parse", "--absolute-git-dir")
    index = os.path.join(git_dir, "update-ide-index")
    environment = {**os.environ, "GIT_INDEX_FILE": index}
    git("read-tree", new, env=environment)
    git("rm", "-r", "-q", "-f", "--cached", "--ignore-unmatch", "--pathspec-from-file=-",
        env=environment, input="\n".join(removed_pathspecs()))
    tree = git("write-tree", env=environment)
    os.remove(index)
    message = re.sub(r"^Upstream-Commit: .*$", f"Upstream-Commit: {new}", message_of(old_base), flags=re.M)
    base = git("commit-tree", tree, "-p", new, "-F", "-", input=message + "\n")
    git("update-ref", NEW_BASE, base)
    count = git("rev-list", "--count", f"{old}..{new}")
    print(f"upstream {old[:10]} -> {new[:10]} ({git('log', '-1', '--format=%cs', new)}), {count} commits")
    print("Nothing is on disk yet. Next: audit.py, then sync.py apply.")


def our_commits():
    commits = []
    for commit in git("rev-list", "--reverse", f"{base_of('main')}..main").split():
        if len(git("rev-list", "--parents", "-n", "1", commit).split()) > 2:
            sys.exit(f"{commit[:10]} is a merge. Our history on top of the removal commit must be linear.")
        if GENERATED not in message_of(commit):
            commits.append(commit)

    def only_this_skill(commit):
        changed = git("show", "--no-renames", "--diff-filter=AM", "--name-only", "--format=", commit).split()
        return all(path == ".gitignore" or path.startswith(".claude/") for path in changed)

    # This skill first: it has to be on disk when a later commit conflicts.
    return sorted(commits, key=lambda commit: not only_this_skill(commit))


def apply():
    require_clean()
    if run("rev-parse", "--verify", "-q", NEW_BASE, check=False).returncode:
        sys.exit("No new base. Run sync.py prepare first.")
    commits = our_commits()
    # Read now: until our commit that adds them is applied, the files of this skill are not on disk.
    replaced = removed_pathspecs()
    # Remembers how a conflict was solved and solves it the same way next time.
    git("config", "rerere.enabled", "true")
    branch = f"update/{date.today():%Y%m%d}-{upstream_of(NEW_BASE)[:8]}"
    git("switch", "-q", "-c", branch, NEW_BASE)
    print(f"{branch}: reapplying {len(commits)} commits")
    finish_picking(run("cherry-pick", "--empty=drop", *commits, check=False), replaced)


def go_on():
    conflicts = git("diff", "--name-only", "--diff-filter=U")
    if conflicts:
        sys.exit("Still in conflict (solve, then `git add`):\n" + conflicts)
    finish_picking(continue_picking(), removed_pathspecs())


def continue_picking():
    return run("cherry-pick", "--continue", check=False, env={**os.environ, "GIT_EDITOR": "true"})


def finish_picking(result, replaced):
    while result.returncode and keep_our_files(replaced):
        result = continue_picking()
    if result.returncode:
        print(result.stdout + result.stderr)
        print("In conflict:\n" + git("diff", "--name-only", "--diff-filter=U"))
        sys.exit("Solve it keeping the commit's purpose, `git add` the files, then run sync.py continue")
    generate()


def keep_our_files(pathspecs):
    """Takes our version of the files in conflict that upstream's version is never used of (README.md).

    False when another file is in conflict too, or none is."""
    conflicts = set(filter(None, git("diff", "--name-only", "--diff-filter=U").split("\n")))
    ours = set(git("ls-files", "--", *pathspecs).split("\n"))
    if not conflicts or conflicts - ours:
        return False
    for path in conflicts:
        git("checkout", "--theirs", "--", path)
        git("add", "--", path)
    return True


def generate():
    require_clean()
    root = git("rev-parse", "--show-toplevel")
    for script, arguments, title in [
            ("prune_lock.py", REMOVED_CRATES, "Prune Cargo.lock for the removed crates"),
            ("clean_docs.py", [], "Remove links to the original project from the docs")]:
        if subprocess.run([sys.executable, "-I", os.path.join(HERE, script), *arguments], cwd=root).returncode:
            git("checkout", "--", ".")
            sys.exit(f"{script} failed. Fix it on this branch, commit that, then run sync.py generate again.")
        if git("status", "--porcelain"):
            git("commit", "-q", "-a", "-F", "-", input=f"{title}\n\nRegenerated by {script} on every update; "
                f"never reapplied.\n\n{GENERATED}\n{CO_AUTHOR}\n")
    print("Commits on the new base:\n" + git("log", "--oneline", f"{base_of('HEAD')}..HEAD"))


def finish():
    require_clean()
    branch = git("branch", "--show-current")
    if not branch.startswith("update/"):
        sys.exit("Not on an update branch.")
    if subprocess.run([sys.executable, "-I", os.path.join(HERE, "verify.py")]).returncode:
        sys.exit("verify.py failed; main is unchanged.")
    backup = f"backup/{date.today():%Y%m%d}-{git('rev-parse', '--short', 'main')}"
    git("tag", "-f", backup, "main")
    git("branch", "-f", "main", branch)
    git("switch", "-q", "main")
    git("branch", "-q", "-D", branch)
    git("update-ref", "-d", NEW_BASE)
    print(f"main is updated; the previous one is the tag {backup}. Nothing is pushed. To publish it:")
    print("  git push --force-with-lease origin main")


def abort():
    run("cherry-pick", "--abort", check=False)
    require_clean()
    branch = git("branch", "--show-current")
    git("switch", "-q", "main")
    if branch.startswith("update/"):
        git("branch", "-q", "-D", branch)
    run("update-ref", "-d", NEW_BASE, check=False)
    print("Back on main; nothing changed.")


if __name__ == "__main__":
    commands = {"prepare": prepare, "apply": apply, "continue": go_on, "generate": generate, "finish": finish, "abort": abort}
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](*sys.argv[2:])
