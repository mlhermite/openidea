<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="src-tauri/icons/source/openidea-wordmark-dark.svg">
    <img src="src-tauri/icons/source/openidea-wordmark.svg" alt="OpenIDEA" height="56">
  </picture>
</p>

A personal fork of OpenIDEA, the desktop IDE that works like IntelliJ IDEA and is written in Rust. This version is built
to make no network connection you did not ask for.

It has what the original has: an editor with code insight for 60+ languages, a debugger, Git, a terminal, database and
HTTP clients, remote development and coding agents.

> [!NOTE]
> This fork publishes no builds and offers no support. You compile it yourself. It is not affiliated with the
> original project or with JetBrains.

## What is different

**Removed**

- Update checks and every other background lookup: plugin index, tool and dependency versions, GitHub polling.
- The built-in pairing relay and public relay servers. Devices pair directly, or through a relay you configure.
- Reading the login files of Claude, Codex, Cursor, Gemini and other AI tools to show their usage.
- Sending your GitHub login along with tool downloads.
- Downloads that language servers start by themselves: schemas, type packages, vulnerability data.
- Remote images in GitHub comments.
- The debug port that let any local program run commands through a development build.

**Changed**

- Coding agents ask before they edit files or run commands. The original approves everything by default.

**Still connects, when you ask for it**

- Installing tools and plugins, package search, Git remotes, GitHub views, databases, HTTP requests, SSH, agents.
- Programs the IDE starts, such as language servers, npm, Gradle or an AI agent, make their own connections. Use a
  firewall if you need to control those.

## Build

You need [mise](https://mise.jdx.dev), which installs the right Node.js, pnpm and Rust versions, and the C toolchain of
your system (Xcode on macOS).

```sh
mise install
mise exec -- pnpm install
mise exec -- pnpm tauri build --bundles app
```

On macOS the app is written to `target/release/bundle/macos/OpenIDEA.app`. Sign it for your own computer, then open it:

```sh
codesign --force --deep --sign - target/release/bundle/macos/OpenIDEA.app
open target/release/bundle/macos/OpenIDEA.app
```

The build has been tested on macOS 27 with Apple silicon. The code also targets Windows and Linux, where this fork is
untested; leave out `--bundles app` there. Expect about 9 GB of build files.

Building runs code from about 1,800 third-party packages. To limit what they can reach, download the dependencies
first (`pnpm install --ignore-scripts`, `cargo fetch --locked`) and compile without network access.

## Develop

| Task                       | Command                                              |
| -------------------------- | ---------------------------------------------------- |
| Run a development build    | `pnpm tauri dev`                                     |
| Frontend tests             | `pnpm test`                                          |
| Rust tests                 | `cargo test -p <crate>`                              |
| Types, lint and formatting | `pnpm typecheck` · `pnpm lint` · `pnpm format:check` |

| Folder                      | Contents                                               |
| --------------------------- | ------------------------------------------------------ |
| `src/`                      | The interface: React and CodeMirror                    |
| `src-tauri/`                | The desktop shell                                      |
| `crates/`                   | The backend, one crate per area                        |
| `languages/`, `generators/` | Supported languages and project templates              |
| `plugins/`, `sdk/`, `wit/`  | Plugin guide, SDK and API                              |
| `docs/`                     | The original project's manual; parts do not apply here |

`CLAUDE.md` explains how the fork is organised and where each connection was removed.

## Update to a newer version

The fork is the original source at one commit, minus some files, plus a short list of commits. The `update-ide` skill
for Claude Code moves it to a newer version: it inspects the new code for added network traffic and malware before
writing it to disk, applies the fork's commits again and checks that every removal still holds.

Do not use GitHub's "Sync fork" button. It brings back everything listed above.

## License

[Apache 2.0](LICENSE), like the original. Copyright 2026 OpenIDEA contributors; see [NOTICE](NOTICE) for the software
and icons it includes. The changes made in this fork are the commits on top of the original source.

IntelliJ IDEA is a trademark of JetBrains s.r.o.
