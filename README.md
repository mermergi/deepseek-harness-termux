# deepseek-harness-termux

English | [中文](README.zh.md)

Compatibility patches plus a one-tap launcher that get [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) (`dsh`) running on **Android / Termux**.

dsh officially supports Linux, macOS and Windows. Android (Termux, bionic libc) is missing several prerequisites it assumes, so `npx @deepseek-ai/dsh web` from the official README **will not start** on a phone. This repository collects the **27 patches** that are verified to work on a real device into one idempotent script (`android-fix.mjs`), provides launch steps you can copy directly, and ships a **locally built Android shell app** — it starts the server, and adds a floating status bubble, a notification island, a file picker, and a restart button in the settings page.

Most of the patches are Android platform gaps; patch 9 is a performance tweak; patches 10–15 come from `0.1.6-alpha.2` and its new plugin page; patch 16 repairs the global `node-gyp`, which only matters for plugins that compile native code on the device; patch 17 repairs plugin bundles that reference an icon this dsh no longer ships; patches 18 and 19 come from `0.1.7-alpha.1` — the module farm `link` mode used to build and the runtime resolution interception that cannot load on Android; patch 20 keeps plugin metadata readable now that patch 19 leaves the internal module loader uninstalled; patch 21 recovers the writer locks a killed process leaves behind, which otherwise freeze every plugin install for good; patch 22 teaches the plugin market's own validator the list-valued bundle patch `0.1.7` introduced, without which the market rolls back every install it attempts; patch 23 maps Node's `android` platform onto the Linux process inspector, without which the right-sidebar terminal refuses to open at all; patch 24 adds the session-initialization prompt editor, the default-preset picker and the restart button to the General settings page, so a new session can start from the instructions you want without editing files over adb or a terminal; patch 25 makes a clipped file path expandable by tap (a touch screen cannot hover for the full path), patch 26 turns "show file location" into "copy the full path" on Android, where no file manager exists to reveal into, and patch 27 gives the authenticated file route byte ranges so a video can stream and seek in the sidebar instead of being copied out of Termux.

## Table of contents

- [Demo](#demo)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Desktop one-tap launch](#desktop-one-tap-launch)
- [Native Android app](#native-android-app-optional)
- [PhoneUse plugin (optional)](#phoneuse-plugin-optional)
- [Security notice (read this)](#security-notice-read-this)
- [Repository layout](#repository-layout)
- [Patch list](#patch-list)
- [Default prompt for new sessions](#default-prompt-for-new-sessions)
- [Installing plugins](#installing-plugins)
- [Restarting](#restarting)
- [Safe upgrade (recommended)](#safe-upgrade-recommended)
- [After reinstalling or upgrading](#after-reinstalling-or-upgrading)
- [Verification and notes](#verification-and-notes)

## Demo

![An animated illustration of a hippo riding a bicycle](hippo-bicycle.webp)

Three renderings of the same illustration, left behind by testing how dsh actually runs on this device. They are not screenshots: the PNG is byte-for-byte what this device's `sharp` produces from the SVG, and that is the same WebAssembly `sharp` dsh uses for attachments on Android (patch 4), so the set doubles as evidence that the image path works end to end.

| File | Format | Size | Dimensions | Frames |
|---|---|---|---|---|
| [`hippo-bicycle.svg`](hippo-bicycle.svg) | SVG, SMIL-animated (18 `<animate>` elements) | 13 KB | 800×600 | — |
| [`hippo-bicycle.png`](hippo-bicycle.png) | PNG | 58 KB | 800×600 | 1 |
| [`hippo-bicycle.webp`](hippo-bicycle.webp) | animated WebP | 279 KB | 480×360 | 24 |

The animated WebP is five times the size of the static PNG while covering fewer pixels, because it carries 24 distinct frames. Count them yourself, from the directory dsh was installed into (the one from step 2, where `sharp` lives) and pointing at the file in your clone:

```sh
cd ~/dsh
node -e "require('sharp')(process.argv[1]).metadata().then(m => console.log(m.pages))" \
  ~/deepseek-harness-termux/hippo-bicycle.webp
```

## Requirements

| Item | Requirement |
|---|---|
| OS | Android + Termux (verified on aarch64) |
| Node.js | `^22.19.0 \|\| >=24.0.0`; `0.4.1-alpha.1` declares `^24.22.3 \|\| >=26.13.1`. Verified on v26.14.0 (and earlier on v26.4.0, which npm's engine check flags — only a warning: the tree installs and boots fine) |
| Build toolchain | `clang` + `make` + `python` (node-pty ships no Android prebuild, so node-gyp has to compile it on device) |
| Search tool | `ripgrep` (`pkg install ripgrep`): `@vscode/ripgrep` has no Android build, see patch 6; with no `rg` on `PATH` the `glob`/`grep` tools are unavailable |
| Disk | roughly 420 MB (dsh pulls in about 660 npm packages; `0.4.1-alpha.1` measured 665 and ~437 MB apparent on this device, `0.4.0-rc.1` 662 / 415 MB, `0.4.0-alpha.1` 657 / 414 MB, `0.3.0-rc.4` 659 / 414 MB, `0.3.0-rc.2` 659 / 413 MB, `0.3.0-rc.1` 660 / 412 MB, `0.2.3-alpha.4` 648 / 395 MB, `0.2.2-rc.5` 667 / 903 MB) |
| Network | access to the npm registry and to the model API of your choice (DeepSeek official, or a compatible gateway) |

## Quick start

### Option A: one command

```sh
curl -fsSL -o install.sh \
  https://raw.githubusercontent.com/mermergi/deepseek-harness-termux/main/install.sh
bash install.sh --deps
```

`install.sh` works through the following in order: check the Node version and the build toolchain → install dsh into `~/dsh` → add `@img/sharp-wasm32` → apply the compatibility patches → install the silent launcher at `~/.shortcuts/tasks/start_dsh.sh` (plus a visible-terminal copy at `~/dsh/start_dsh-terminal.sh`). **It is safe to re-run**: if it fails, fix the cause and run it again; steps that already succeeded are skipped.

| Flag | Effect |
|---|---|
| `--deps` | also install the Termux dependencies with `pkg install` (nodejs python clang make) |
| `--dir ~/foo` | install somewhere else (the path is written into the launcher's `DSH_DIR`) |
| `--version 0.4.1-alpha.1` | pin the dsh version, for reproducibility |

### Option B: manual, step by step

If you would rather not run a script, follow the steps below — they do exactly what option A does, and they make it clear what each step is for.

#### 1. Install the dependencies

```sh
pkg update && pkg install -y nodejs python clang make
node -v   # needs >= 24 (or 22.19+)
```

#### 2. Install dsh into a fixed directory

```sh
mkdir -p ~/dsh && cd ~/dsh
npm install --ignore-scripts @deepseek-ai/dsh
npm install @img/sharp-wasm32 sharp
```

Three things matter here:

- **Do not use `npx`.** `npx` unpacks the package into a temporary directory, so the patches have no stable place to land. Install into a fixed directory such as `~/dsh`.
- **`@img/sharp-wasm32` is not optional.** `sharp` ships no android-arm64 prebuild, and without it the attachment plugin crashes dsh **during startup**.
- **`--ignore-scripts` is required on the dsh install.** `koffi`, a dependency of dsh, runs a CMake build in its postinstall; that fails on Termux and npm then abandons the whole install. Nothing on this host loads the koffi binding — the working tree carries no koffi binaries either.

> To reproduce the release verified in this document: `0.4.1-alpha.1` (npm's `alpha` tag; `latest` and `next` are both `0.4.0-rc.2`). See [Which version to install](#which-version-to-install).

#### 3. Apply the patches

```sh
curl -fsSL -o ~/dsh/android-fix.mjs \
  https://raw.githubusercontent.com/mermergi/deepseek-harness-termux/main/android-fix.mjs
node ~/dsh/android-fix.mjs
```

The script is **idempotent**: anything already patched is skipped, and it exits quietly when there is nothing to do. It prints every change it makes.

#### 4. Launch

```sh
node ~/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js web
```

It prints a URL carrying a token (by default `http://127.0.0.1:3080`) and opens the browser for you. The first time, enter your DeepSeek API key once under **Settings → Models** — it is written to `~/.dsh/.credentials.yaml` and you will not be asked for it again.

> **Why not `node_modules/.bin/dsh`:** that shim's shebang is `#!/usr/bin/env node`, and Termux has no `/usr/bin/env`. In an interactive shell, `termux-exec`'s `LD_PRELOAD` rewrites the shebang, so executing it directly **does work** — but a fresh session started by Termux:Widget has no such preload and fails outright:
>
> ```
> .../node_modules/.bin/dsh: /usr/bin/env: bad interpreter: No such file or directory
> ```
>
> That is why the scripts always start the JS entry point through `node` explicitly.

## Desktop one-tap launch

Option A already sets this up; for a manual install, add it:

```sh
mkdir -p ~/.shortcuts/tasks
curl -fsSL -o ~/.shortcuts/tasks/start_dsh.sh \
  https://raw.githubusercontent.com/mermergi/deepseek-harness-termux/main/start_dsh.sh
chmod +x ~/.shortcuts/tasks/start_dsh.sh
```

Then add a **Termux:Widget** widget to your home screen and tap `start_dsh`.

**Why `tasks/`**: Termux:Widget opens a new terminal session for scripts at the **top level** of `~/.shortcuts/` (a window pops up on every tap); only scripts under `~/.shortcuts/tasks/` run in the background. A silent entry therefore has to live in `tasks/`.

- Launching is **silent**: a tap only shows a Termux:API toast (`⏳ DSH 启动中` → `✅ DSH 已启动  `) and then the browser opens. For live output, run `~/dsh/start_dsh-terminal.sh` in a terminal.
- The toast needs the Termux:API app; without it nothing breaks, you just lose the feedback.
- The script's file name must be **ASCII**. A Chinese file name fails outright under Termux:Widget: `env: '<path>': No such file or directory`.
- The script re-runs the patches before starting, so one tap keeps working after dsh is upgraded or reinstalled.
- Tapping it again: if the port is already in use it only opens the browser. After the first launch the browser holds a 30-day login cookie, so the token stops mattering; the script never starts a second instance either.
- If your install directory is not `~/dsh`: change `DSH_DIR` at the top of the script, or override it with `DSH_DIR=/your/path`.

## Native Android app (optional)

If you would rather not use a browser, install [`android-app/`](android-app/README.md) — a
self-signed APK built **on the phone itself** with `aapt2` + `javac` + `d8`, no PC and no
Android Studio required:

```sh
bash android-app/install.sh                    # the Termux half (bridge scripts + allow-external-apps)
termux-open android-app/prebuilt/dsh.apk       # install the committed APK; no build toolchain needed
```

The APK is only the client (87 KB) — dsh itself lives in Termux (~313 MB), so a fresh phone sets
up the Termux side first. See [android-app/README.md](android-app/README.md#installing-on-a-fresh-phone).

- **Home-screen icon, full screen, no address bar**: a WebView shell; Back navigates the page
  first and only then leaves the app.
- **One tap starts the server**: it drives `~/.dsh-app/bridge.sh` through Termux's
  `RUN_COMMAND`, which needs `allow-external-apps` in `termux.properties` (`install.sh` does it).
- **No repeated login**: the hand-off hands over a `?token=` URL, which is exchanged for a 30-day
  cookie; later launches take a fast path that never touches Termux.
- **Two small niceties**: pull-to-refresh at the top of the page, and a floating bubble that shows
  `working / idle / server stopped` while you are in another app. The state is not guessed — it reads
  the last `turn/start` / `turn/end` in the session log, so waiting on the model and long silent tool
  calls are both classified correctly. Dragging the bubble to a screen edge snaps it into a slim
  half-ellipse handle whose fill colour carries the state.
- **It keeps the server reachable**: a foreground `specialUse` keep-alive service probes
  `http://127.0.0.1:3080/` every 10 s and dispatches the bridge when the port stops answering. That is
  the fix for two Android behaviours: the cached-app freezer (a frozen Termux keeps its socket but
  answers nothing) and the force-stop that clearing the recent-tasks card performs. Its notification
  carries a stop action. The probe runs on a worker thread — on the main looper
  `HttpURLConnection` throws `NetworkOnMainThreadException` and the error is swallowed, which made
  the first build claim "backend offline" forever.
- **New-session controls in the app**: the General settings page carries the session-initialization
  prompt editor (`$DSH_HOME/AGENTS.md`), the default-preset picker and the restart button (patch 24).
  The prompt is an ordinary file, so the same text is editable from Termux.
- **Shared logs**: everything lives in `~/.dsh-app/`. `start_dsh.sh` no longer logs to `$TMPDIR` —
  Termux wipes `$PREFIX/tmp`, while a running dsh keeps writing to the deleted inode, so the token
  would vanish into thin air. See [android-app/README.md](android-app/README.md) for the full
  write-up.

## PhoneUse plugin (optional)

An agent preset that gives one session eight `phone_*` tools for driving this phone directly: `phone_screenshot` (the screen as an image the model can actually look at), `phone_ui` (the accessibility tree with real device-pixel tap coordinates), `phone_tap` / `phone_swipe` / `phone_key` / `phone_text`, `phone_app`, and `phone_status`. Everything runs through the Termux `adb` client paired to `127.0.0.1`.

```sh
bash phone-use/install.sh
```

It bundles the shipped `standard` preset with one extra row, builds the plugin module, self-checks, then installs the bundle into the web profile through the same pnpm channel the plugin market uses. Restart once, then choose **「标准模式 + PhoneUse」** for a session and the tools are there. (A preset is no longer a `~/.dsh/.agent-presets/` directory — `0.1.7` stopped reading that.)

The same preset mirrors run status into a single Android notification — `运行中 · phone_tap` while it works, `已结束 · 等你指令` when a turn ends, plus a button back to this GUI — so the end of a run is visible without watching the browser.

Prerequisites, the rebuild loop and the security caveat: [`phone-use/README.md`](phone-use/README.md).

## Security notice (read this)

`start_dsh.sh` contains this line:

```sh
export DSH_PERMISSION_MODE=danger-full-access
```

It **disables the sandbox and the approval prompts at the same time**. The reason: on Android neither `bwrap` (bubblewrap) nor Landlock exists, and in a restricted mode (`workspace-write`) dsh then refuses to run any command at all:

```
sandbox mode "workspace-write" is requested but no sandbox backend is usable on
this host; refusing to run the command unconfined.
```

In other words, this device has only two states — "no sandbox" and "cannot run commands" — with nothing in between.

**The cost**: commands the agent runs hold Termux's full privileges, and can read and write your home directory, your SSH keys, and the API keys in other apps' configuration files.

**To take it back**: delete that `export` line (or change it to `read-only` / `workspace-write`). The cost is that shell and terminal tools become unavailable again, leaving file read/write, search and web access.

## Repository layout

| Path | What it is |
|---|---|
| [`android-fix.mjs`](android-fix.mjs) | the 26 idempotent compatibility patches; every launcher runs it first |
| [`install.sh`](install.sh) | one-command install: dependencies → dsh → patches → launcher |
| [`start_dsh.sh`](start_dsh.sh), [`start_dsh-terminal.sh`](start_dsh-terminal.sh) | Termux:Widget launcher (silent) and its visible-terminal twin |
| [`app-scripts/`](app-scripts/README.md) | what the Android app drives, plus the guarded upgrader (`upgrade.mjs`) and its two guards |
| [`android-app/`](android-app/README.md) | the self-built WebView shell APK and its Termux-side bridge |
| [`startup-prompt/`](startup-prompt/) | optional bundle: registers `$DSH_HOME/AGENTS.md` as a system-prompt section |
| [`phone-use/`](phone-use/README.md), [`phone-use-preset/`](phone-use-preset/README.md) | optional phone-control tools and the preset bundle that ships them |
| [`env-probe.sh`](env-probe.sh), [`probes/`](probes/) | environment probes written as hypothesis → experiment → control |
| [`skills/`](skills/README.md) | Android AppFunctions skills (calendar, contacts, feedback, email, SMS, notes) — bash wrappers over the system apps' own AppFunctions; system version and limits in its README |

## Patch list

28 in total; the numbers match the comments in `android-fix.mjs`.

**Android platform gaps** (1–8):

| # | Symptom | Fix |
|---|---|---|
| 1 | Sessions cannot be written: `ERR_FLOCK_UNSUPPORTED_PLATFORM` | allow flock on Android (degrading to a single process; dsh does the same for its browser worker) |
| 2 | Creating files / publishing to disk: `EACCES ... link` | hard-link publishing falls back: `rename` when the source can be discarded, a `COPYFILE_EXCL` copy when it has to survive |
| 3 | Startup crash: `Could not load the "sharp" module` | install `@img/sharp-wasm32` |
| 4 | Startup crash: the HMR service fails to load | the profile's `patchReload` moves from `live` to `startup` |
| 5 | Image sends rejected (shell code `session/agent-busy`) | skip the ancestor-directory fsync when it hits `EACCES`/`EPERM` |
| 6 | `glob`/`grep` report `SEARCH_FAILED` (`ripgrep launch failed`) | supply the missing `@vscode/ripgrep-android-arm64` and forward to the system `rg` |
| 7 | The right side of the settings page is squeezed (phone portrait) | inject a small `<720px` CSS block that stacks the navigation above the content. `0.2.2` rebuilt the dialog as a CSS grid with named areas (`title`/`header`/`nav`/`options`), so the block rewrites `grid-template-areas` there and keeps the flex variant for `0.2.1`; which one is written is read from the installed bundle |
| 8 | "Open config file" does nothing | the android branch uses `termux-open` instead, passing `--content-type` according to the extension |

**Performance** (9):

| # | Symptom | Fix |
|---|---|---|
| 9 | Slow cold start | memoize client bundle composition (~10.6 s → 8 s; best effort, a missing anchor only warns) |

**New in `0.1.6-alpha.2`** (10–11 — skip either and **boot fails outright**):

| # | Symptom | Fix |
|---|---|---|
| 10 | Boot: `host preparation failed: No usable native binding found for node-addon-require-builtin-android-arm64` | restore `resolutionMode`'s default from `runtime` back to `link` in `profile-boot-<hash>.js` |
| 11 | Boot: `--expose-internals is required for HMR service` | drop the hard-coded `dsh-hmr` entry from `dsh-base/cordis.patch.yml` |

**UI, plugins and toolchain** (12–28):

| # | Symptom | Fix |
|---|---|---|
| 12 | Re-tapping a sidebar panel icon does not close it (the page collapses into a sliver) | the panel row toggles: `selectPanel(null)` when already active, returning to the conversation (`0.2.2` moved the click into a `trackEntryClick` + `selectPanel` block; the anchor keeps the whole block because `selectPanel(id)` alone is not unique) |
| 13 | An icon tooltip never goes away after a tap | disable the sidebar's five tooltips (no hover on a touch screen, so the bubble can only linger) |
| 14 | Restarting means reaching for a terminal | a "Restart DSH service" button at the bottom of the General settings page (native ↔ web bridge, with confirmation) |
| 15 | Boot fails after installing a plugin: `Cannot find package '<plugin>'` | link plugins installed into a profile into the install directory; also sweep dangling links |
| 16 | A plugin will not install: `node-pty install … exited with exit status: 127` | repair the global `node-gyp`: point its shebang at the Termux `env`, and turn the PATH entry from a copy back into a symlink |
| 17 | Opening a side chat crashes: `Minified React error #130` | the plugin calls an icon this dsh no longer exports (`IconSendOutline16`); rewrite it to the same glyph at the shipped size. The scan covers every directory a plugin bundles into — `0.1.7` renamed the whole set (`IconX16` → `IconXMedium`) and the market ships its bundle as `client/client.js` |
| 18 | Plugins load from a directory outside `$DSH_HOME` | rebuild `$DSH_HOME/profiles/node_modules` against the install tree: re-point links that resolve elsewhere, prune what this release no longer installs |
| 19 | Boot: `host preparation failed: No usable native binding found for node-addon-require-builtin-android-arm64` (0.1.7) | skip the runtime resolution interception `PluginPackages` installs from its constructor; nothing on the boot path needs it and `link` semantics come back |
| 20 | The plugin list shows `Plugin metadata for <plugin>: Error: Plugin metadata requires the Node module resolver` for every plugin, official built-ins included | patch 19 removed the internal loader that `readPluginMeta` resolves locale files and `package.json` through, so it falls back to `import-meta-resolve`'s `moduleResolve` (equal to the internal resolver on all 882 checked resolutions; public `resolve` is not — it skips the file-existence check) |
| 21 | A plugin install or market update hangs on "installing" forever, then fails with `atomic-write: timed out waiting for the writer lock` | a restart (or a cancelled install) kills the writer that holds `<file>.lock`, and nothing ever clears it — that is deliberate upstream ("orphan recovery is an operator action"). At every launch, remove only locks whose pid is provably gone; a live holder and an unrecognised file are left alone |
| 22 | Every market install or update rolls back: `trial validation failed — bundle declares no dsh.bundle.patch` — and the rollback rewrites the market from npm, which wipes patch 17 and brings React #130 back | `0.1.7`'s `@deepseek-ai/dsh-web-app` declares `dsh.bundle.patch` as a **list of five files** (the app plus the four presets). The boot accepts a path or a list (`bundlePatchFiles()`), but the market's `buildBundleLayers()` still reads the field as a string and fails the official layer. Teach it both shapes — in the layer build and in the composed-row list — so the trial replays the same composition as the boot. `1.55.0` carries the same string-only check, so updating the market does not fix it |
| 23 | New terminal in the right sidebar never opens: `subprocess-local: terminal inspection is unsupported on platform android` | Node reports `android`, never `linux`, on Termux, and the inspector factory knows linux/darwin/win32 only — it throws before the pty is allocated. Android *is* Linux for everything it then touches: `/proc` keeps the standard layout and is readable for our own children (`stat`, `fd/0`, `task/<tid>/syscall` all verified on device), bionic uses the same arm64 syscall numbers the inspector carries, and node-pty spawns a working pty here. Map `android` onto the Linux inspector (and onto the exited-shell classification that reads the same table). Process *containment* deliberately stays on the fallback path: the linux-scope probe needs user systemd or a private bootstrap, and that path only warns |
| 24 | No way to set the prompt a new session starts from, or its default preset, without editing files | the General settings page gets the session-initialization prompt editor (reads and writes `$DSH_HOME/AGENTS.md` through the loopback status daemon on port 3098, because the app runs as a different UID and cannot touch Termux's home), the default-preset picker (`agent-preset-registry` through the ordinary settings RPC) and the restart button. The prompt is an ordinary file: the editor is a convenience, not a new storage format |
| 25 | A long path in the file-preview header can never be read in full: it is clipped from the left with a fade, and the complete path lives only in the `title` attribute — a touch screen cannot hover | tap the path and it expands in place (the header grows, the path wraps); tap again to collapse. The label the shell uses is a prebuilt copy, so the patch replaces the two call sites in the document-preview plugin, whose bundle is served from disk |
| 26 | "Show file location" can only fail: `无法显示文件位置，请重试` (could not show the file location) | Android has no file manager to reveal a path in — `nativeFileManager()` answers null for `android`, so the button is dead by construction. On Android the same control copies the absolute path through the clipboard helper and confirms with a toast; the label and icon change to "copy full path". Opening the file with a native application is untouched |
| 27 | A video in the sidebar cannot play: `/api/file` reads the whole file, ignores `Range`, and refuses anything over 20 MB with `413`, so a media element gets `200`/`413` and gives up | honour one byte range per `GET` (`206` + `Content-Range` + `Accept-Ranges`, one bounded 8 MB window), answer `416` for a range that cannot be satisfied, and let `HEAD` report the size; the plain non-ranged `GET` keeps its 20 MB cap. `0.2.2` rewrote this handler to answer a bare `?path=` with `302` to `?path=…&v=…` and only serve the versioned URL, so the patch also keeps `HEAD`/range requests exempt from the whole-file cap that now sits at the top of the function. |
| 28 | The right-sidebar terminal dies: `terminals are unavailable because node-pty cannot be loaded` | node-pty ships no android-arm64 prebuild and the linux-arm64 one links glibc; compile it from its own `binding.gyp` with the node-gyp patch 16 repairs (`node-gyp rebuild`), idempotently, at every android-fix run |

`0.2.2-rc.5` builds its client bundles **minified** (one line, backticked literals, no spaces), so
patches 12, 13, 14, 24, 25 and 26 carry a second, minified anchor set next to the readable one; the
script picks whichever shape the installed bundle has. `0.2.3` moved the primitives module to the
`/client` subpath under a renamed binding (`_deepseek_ai_dsh_client_ui_primitives_client`) and turned
the General settings page into a list of groups, so those anchors are built from whatever binding the
bundle declares and the prompt/restart block now renders next to (not inside) the grouped page.
`0.2.3-alpha.4` moved the file-write publish step into `@deepseek-ai/dsh-util-file-operations`, which
consults an overridable `hooks.linkFile`; the hard-link patch wires that hook instead of rewriting a
call site there.

`0.3.0` changes nothing in the patched client bundles, so `android-fix.mjs` is unchanged from
`0.2.3-alpha.4` — every patch applies as-is on `0.3.0-alpha.1` and `0.3.0-rc.4`. Two things in a
*profile* need attention instead: the `agent-loop` config no longer accepts `agents` (schema
`z.never()`, "Removed. Create and resume Agents through `ctx.agents`"), so a profile still carrying
`agents: []` fails validation and the whole boot aborts — drop that key. And plugins have to declare
`0.3.0` in their peer/engine ranges before they load: `dshmarket` needs ≥ 1.88.1 (peer
`@deepseek-ai/dsh-settings` adds `^0.3.0-alpha.1`, which `0.3.0-rc.4` satisfies). A minified build
also means the anchors will need re-checking at every future release.

`0.4.0-alpha.1` removes the `workflow` and `ralph` tools and their packages
(`@deepseek-ai/dsh-workflow-ptc`, `@deepseek-ai/dsh-tool-workflow`, `@deepseek-ai/dsh-tool-ralph`,
`@deepseek-ai/dsh-client-ui-workflow-run`, `@deepseek-ai/dsh-experimental-ralph-bundle`): a profile
or preset plugin list that still names them leaves the preset `broken` ("never started") — drop
those rows, the `isolate: workflowEngine` that only served them, and regenerate the phone-use
preset (`node phone-use-preset/generate.mjs --dsh-dir ~/dsh`: the shipped `standard` also reshaped —
the delegation group is gone, `tool-cordis` / `tool-document` / `progress-updates` were added). The
plugin compatibility gate (a bundle is skipped unless its engine or DSH peer range names this
release) now needs `dshmarket` ≥ 1.88.10 (peer adds `^0.4.0-alpha.1`) and `^0.4.0-alpha.1` in
`@local/ttsrv-engine`'s `engines.dsh`. `workspace` (and `schedule`) storage moves to version 3 at
the first start: back up `~/.dsh/storages/workspace.json` (and `schedule.json`) first if you may
roll back, because an earlier release refuses the rewritten file. `android-fix.mjs` changes one
anchor: `dsh-session-persistence-jsonl` imports `rename` itself now, so the hard-link patch only
appends its helper and leaves the import list alone (adding the name again is a duplicate-binding
`SyntaxError` at import).

`0.4.0-rc.1` (the `next` tag; it rolls up `alpha.2` and `alpha.3`) needs no change to this
device's profile or to `android-fix.mjs` — the patches apply as-is and the rehearsal boots the
same composition. Worth knowing for a custom profile: the Cordis timer service key is now
`std:timer` (a plugin injecting `timer` no longer activates), `ctx.agentLoop.create()` is
`ctx.agents.create()`, `@deepseek-ai/dsh-ptc-runtime-node` drops `executionMode` /
`scriptPersistence` / `replScoped`, `dsh-compaction-basic`'s pressure trigger no longer deducts
the output cap (defaults `thresholdRatio` 0.9, `headroomTokens` 32768), and `session/search` is
the streamed `session/searchStream`.

`0.4.1-alpha.1` (the `alpha` tag; `latest` and `next` are both `0.4.0-rc.2`) needs no profile or
`android-fix.mjs` change either — the same 250 plugin entries come up, 0 failed or stalled. It does
change how a Session is composed: Web starts in Agent Mode (`ptc`, programmatic tool calls),
`standard` becomes Legacy (disabled by default), `minimal` is hidden, and the built-in Creator
preset (`cordis`) is gone — saved standard/minimal/cordis defaults now select Agent Mode, while
existing standard/cordis sessions and scheduled tasks keep Legacy (`legacyIds`, toggle under
Settings → Session modes → Advanced). On this device `agentPresets/list` now returns four presets:
`ptc` (default), `chat`, `bili-operator`, `phone-use`. Custom presets no longer get native
Computer use without an explicit `@deepseek-ai/dsh-tool-cua` row. Cordis API: `CordisError` is
`FiberError` (`INACTIVE_EFFECT` → `NOT_LIVE` / `DISPOSED`), `fiber.uid` is deprecated for
`fiber.id` + `isDisposed`, `runtime.fibers` is a Set, a bail listener returning `false` now stops
the chain, and `agentPresets.select(agent, id)` replaces `recompose(agent.ctx, id)`.

The reasoning, the trade-offs and the traps are written up in the comments of `android-fix.mjs`. To check whether the patches are in place: `grep -rl ANDROID_ node_modules`.

**Patches 10 and 11 are worth remembering separately**: they are what `0.1.6-alpha.2` introduced relative to `alpha.1`, and without them nothing boots at all. The root cause of 10 is upstream wiring a **platform-specific native dependency** into the boot path every platform takes, for a package that has never shipped an `android-arm64` build. Patch 15 is patch 10's side effect: `link` mode also turns off the profile-plugin resolution route.

## Default prompt for new sessions

The General settings page (patch 24) edits `$DSH_HOME/AGENTS.md` — the agent loader's *user-global*
instruction file — and picks the default preset. Both decide how a new session starts, and neither
needs Termux any more.

`$DSH_HOME/AGENTS.md` normally reaches the model as a per-turn `<system-reminder>`, which is what
makes a mid-session edit take effect. If you want it inside the **initial system prompt** instead —
before the first user message, with system-role weight — install the optional
[`startup-prompt/`](startup-prompt/) bundle. The two paths coexist by design; its README explains how
to keep only one.

## Installing plugins

Install from the plugin market in the UI, then **restart once** (Settings → General → the button at the bottom). The patch links the plugin into the install directory — without that link the loader cannot find it, the whole plugin tree fails, and nothing boots.

Install **from npm** (`pnpm add dshmarket`), not from the **git URL** the market offers: a git install triggers pnpm's build-script allowlist (`ERR_PNPM_GIT_DEP_PREPARE_NOT_ALLOWED`), and once allowed it needs to run `tsc` on the phone — but git dependencies do not get their `devDependencies`, so you get `tsc: not found`. The npm package is already built and needs no compilation.

**Some plugins carry a native dependency** (`node-pty` is the common one). No Android prebuild exists for it, so it has to be compiled on the phone. Three things have to line up:

1. The build tools: `pkg install python clang make` (usually already present).
2. pnpm permission for that dependency to run its build script — in the profile's `pnpm-workspace.yaml`:
   ```yaml
   allowBuilds:
     node-pty: true
   ```
   Without it you get `ERR_PNPM_IGNORED_BUILDS`.
3. A working `node-gyp` — **patch 16 repairs it automatically**.

With all three, the compile runs on the device (measured here: `node-pty@1.1.0` in about 2.4 s), no prebuilt package needed.

## Restarting

Three ways, pick one:

- Settings → General → "Restart DSH service" at the bottom (**in the app, fastest**)
- The splash screen's "重新登录" button (appears when connecting fails)
- In Termux: `bash ~/.dsh-app/bridge.sh --restart`

Do not use `~/.shortcuts/tasks/start_dsh.sh` to restart — it only opens a browser when port 3080 is already taken, it does not restart the server.

A restart interrupts whatever turn is in flight.

## Safe upgrade (recommended)

Upgrading by hand is how this install broke twice: a server kept serving from a tree that had been swapped under it, so the WebView loaded a client shell from one release against the API of another (`web boot: N entries did not activate`, plugin-load failure page). Use the guarded upgrader instead:

```sh
node ~/.dsh-app/upgrade.mjs            # upgrade to the `next` dist-tag
node ~/.dsh-app/upgrade.mjs 0.4.1-alpha.1 # explicit version
node ~/.dsh-app/upgrade.mjs --dry-run  # plan only
```

It stages the release, applies the patches and boots it on a spare port against a throwaway copy of the profile **before** touching the live server; a release that fails that rehearsal exits `10` and the running session is never interrupted. It then owns the stop → atomic swap → patch → start → health-check sequence and rolls back by itself on failure (exit `20`). The previous tree stays patched at `~/dsh.prev` for an instant manual rollback. See [app-scripts/README.md](app-scripts/README.md) for the guards in `ensure-server.mjs` (install-generation binding, auto-rollback after two bad boots).

If you ask for the upgrade from *inside* dsh — an agent turn, a sidebar terminal — the stop kills the caller mid-run, so start it in its own session and let it outlive the server:

```sh
setsid nohup bash ~/.dsh-app/upgrade-detached.sh 0.4.1-alpha.1 >/dev/null 2>&1 &
```

The app disconnects for the duration of the swap and comes back when the new tree passes its checks; reopen it afterwards. Progress and the verdict land in `~/.dsh-app/upgrade-detached.log`.

## After reinstalling or upgrading

`npm install` overwrites everything inside `node_modules`, so **the patches are lost**. The fix is to run them again:

```sh
node ~/dsh/android-fix.mjs
```

When you launch through this repository's `start_dsh.sh`, that step happens automatically; the app bridge does it too (it re-runs the script before every server start).

That re-run only re-applies patches. A **version** change should go through the [guarded upgrader](#safe-upgrade-recommended): it replaces the tree atomically instead of installing on top of a live one.

### Which version to install

**`0.4.1-alpha.1` is recommended for a fresh install** — the release verified end to end here (2026-12-30):

```sh
cd ~/dsh
npm install --ignore-scripts \
  @deepseek-ai/dsh@0.4.1-alpha.1 @deepseek-ai/dsh-client-ui-primitives@0.4.1-alpha.1
npm install @img/sharp-wasm32 sharp
node ~/dsh/android-fix.mjs
```

`0.4.1-alpha.1` is npm's `alpha` tag while `latest` and `next` are both `0.4.0-rc.2`, so a bare `npm install @deepseek-ai/dsh` resolves to rc.2; pin the version anyway. `0.4.0-rc.1`, `0.4.0-alpha.1`, `0.3.0-rc.4`, `0.3.0-rc.2`, `0.3.0-rc.1`, `0.3.0-alpha.1`,
`0.2.3-alpha.4`, `0.2.3-alpha.3`, `0.2.2-rc.5`, `0.2.2-alpha.2` and `0.2.1-rc.2` are the previous
releases verified here and the patches still cover them, so a rollback keeps working.

The patches read the shapes they find in the installed bundle, so one `android-fix.mjs` serves both
releases: `0.2.2` rebuilt the settings dialog as a CSS grid (patch 7), moved the "show file
location" outcome plumbing into a shared `report` seat (patch 26), and made `/api/file` redirect a
bare path to a versioned URL (patch 27).

Upgrading an existing install: use the [guarded upgrader](#safe-upgrade-recommended) instead of
installing on top of a live tree. It rejects a regressed release before the running server is
stopped, and rolls back by itself when the new tree fails its health check.

### On pinning versions

Older `@deepseek-ai/dsh` releases declare their sibling packages as `^0.1.6-alpha.1`, and a plain install resolves those to `alpha.2` entries whose exports the core still imports (`watchUserPatches`), so even a rolled-back install will not start.

If you hit a tree whose versions do not line up, install once with a cutoff from before those siblings were published:

```sh
npm install --before=2026-09-16T23:59:00Z @deepseek-ai/dsh@0.1.6-alpha.1 @img/sharp-wasm32 sharp
node ~/dsh/android-fix.mjs
```

Keep `package-lock.json`: it is what holds that tree together. If it breaks anyway, `npm ci` restores it.

`~/dsh/package.json` currently pins `@deepseek-ai/dsh` to an **exact version** (no caret), so it will not drift upward without you asking.

### Dependency tree layout

A `Cannot find package '@deepseek-ai/dsh-plugin-manager'`-style error after installing usually means the tree got **nested** — typically because `package.json` carries a top-level dependency that conflicts with what `dsh` wants internally.

Check:

```sh
ls ~/dsh/node_modules/@deepseek-ai/dsh/node_modules/   # anything here means nesting
```

The fix is a **clean reinstall** (an incremental `npm install` will not relayout the tree):

```sh
cd ~/dsh
mv node_modules ~/nm-broken        # move it aside first, do not delete
rm -f package-lock.json
npm install
node ~/dsh/android-fix.mjs
```

### Smoke-test before you restart

After an upgrade or a config change, **start an instance on another port** instead of restarting the live one:

```sh
cd ~/dsh
timeout 45 node node_modules/@deepseek-ai/dsh/lib/bin.js web --no-open --port 3599
```

Seeing `dsh web: http://127.0.0.1:3599/?token=...` means it worked (being killed by the timeout is expected). Fix any error first; do not restart into it.

This has paid off twice: once catching a plugin package that never installed, once catching a nested dependency tree.

dsh is in developer preview and upgrades may bring breaking changes. If the script reports something like `missing ...`, an anchor string in the newer code has changed and the patch needs adjusting against it; required patches do not skip silently — the script names the file that failed to match.

## Verification and notes

**Verified** (Android + Termux, aarch64, Node v26.14.0, 2026-09-15 → 2026-12-27):

- dsh `0.1.5-rc.1` through `0.4.1-alpha.1` install, patch and run; `0.4.1-alpha.1` is the release this document currently targets, `0.4.0-rc.1`, `0.4.0-alpha.1`, `0.3.0-rc.4`, `0.3.0-rc.2`, `0.3.0-rc.1`, `0.3.0-alpha.1`, `0.2.3-alpha.4`, `0.2.3-alpha.3`, `0.2.2-rc.5`, `0.2.2-alpha.2` and `0.2.1-rc.2` the previous ones;
- `0.4.1-alpha.1` on this device: 250 plugin entries with none failed or stalled, the right-sidebar terminal opens, and the `startup-prompt` section lands in the initial system prompt;
- `0.4.1-alpha.1` boots from a patched tree on a spare port against a copy of the live profile, with `/api/file` answering `206` + `Content-Range` for a ranged request on the versioned URL;
- patches 7, 12, 13, 14, 24, 25, 26 and 27 were re-anchored for `0.2.2` (grid settings dialog, `trackEntryClick` row, `report` outcome seat, versioned file route), again for `0.2.2-rc.5` (client bundles ship **minified**), again for `0.2.3-alpha.3` (the primitives module moved to the `/client` subpath under a renamed binding, and the General settings page became a list of groups), again for `0.2.3-alpha.4` (the file-write publish step moved into `dsh-util-file-operations` with an overridable `hooks.linkFile`), and pass unchanged on `0.3.0-alpha.1` and `0.3.0-rc.4`, while `0.4.0-alpha.1` needs the one hard-link import tweak above and `0.4.0-rc.1` / `0.4.1-alpha.1` pass unchanged; every patch still applies to `0.2.1` and both earlier `0.2.2` releases;
- the upgrade guards were exercised in a sandbox: a release that fails its rehearsal is rejected with the live server untouched, a failed post-swap health check rolls back to the previous tree, two bad boots trigger the automatic rollback, and a server started before a tree swap is detected and replaced;
- the Web UI responds and is usable at `127.0.0.1:3080`;
- one real task ran end to end: model call → `write` tool creates a file → `bash` tool runs `cat` → a Chinese report, with the bytes on disk matching expectations;
- plugin install: `dshmarket` installed from npm into the profile, linked into the install tree by the patch, and resolvable by the loader;
- in-app restart button: clicking it made `bridge.log` record the `SIGTERM` to the old pid, the restart and a fresh token, with the new process serving afterwards.

**Notes**:

- To edit configuration, use the settings page in the UI, or `nano ~/.dsh/settings.yaml` in Termux.
- Session data lives in `~/.dsh/sessions/`; note that the conversation content in there is written to disk.
- This repository is released under the [MIT license](LICENSE) (matching dsh upstream).

Upstream documentation: <https://deepseek-harness.github.io/deepseek-harness/> ·
<https://github.com/deepseek-ai/deepseek-harness> (MIT)
