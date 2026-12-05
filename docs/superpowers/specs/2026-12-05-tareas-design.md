# tareas: design

**Intent.** A terminal task manager for Debian-family systems that looks beautiful the moment it
opens, and that also installs on locked-down, offline machines (school PCs, USB stick).

**Approved by the user on 2026-12-05.** The user's two specs are combined. Where they differ the
second (styles, keys, content) wins, so Esencial has minimal motion.

## Approaches
1. **Shared cell canvas (chosen).** Each style paints into an off-screen canvas; one Textual widget
   emits only changed lines. Allows full-screen transitions and backgrounds behind panels.
2. Standard Textual widgets: quicker, but full-screen effects and backgrounds are clumsy.

## Decisions
- Continuous effects are confined (plasma in the Neón header, sparse rain in Consola). Full-screen
  effects only run during intros and transitions. Time-based, about 20-30 fps.
- Data is collected in a worker thread every 1 s (adjustable).
- Styles: Esencial, Neón, Consola (ids essential, neon, console). Themes: orange, blue, green,
  purple, red, cyan, pink, amber; every UI colour derives from the theme; theme changes morph.
- Keys: as in the spec, plus `a` for reduced motion.
- Flags: --estilo, --tema, --ascii, --sin-intro, --sin-animaciones.
- Install: venv; else venv --without-pip + bootstrapped pip; else unpack wheels into the app's
  private folder. Never --break-system-packages. vendor/ enables offline installs.
- The .deb bundles its libraries, so it installs offline.
- UI text in Spanish. Minimum terminal 80x24.

## Non-goals
Remote monitoring, and configuration beyond style, theme, interval and motion.

## Verification
Unit and headless tests; install.sh and a test run on debian:12, debian:13, ubuntu:22.04,
ubuntu:24.04 and Mint 22; each style launched for real; own CPU use measured per style.
