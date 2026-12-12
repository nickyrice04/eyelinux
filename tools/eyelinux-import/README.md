# Eyelinux App Import

**Built and tested with fixtures.** This registers software owned and trusted by the person at
the keyboard. There is no downloader, automatic execution, privileged install, drive mount,
or change to copy protection or anti-cheat. A header check can reject the wrong format.
It cannot establish provenance or predict whether an app will work.

## Try it

From this directory on either system, inspect a local file or run the offline tests. Set
`TMPDIR` inside the ignored tree on the macOS host. Tests create synthetic headers there and
mock every program launch.

```sh
mkdir -p ../../build/eyelinux-import
TMPDIR="$PWD/../../build/eyelinux-import" python3 -I -B -m unittest discover -s . -v
python3 -I -B eyeimport.py inspect "/path/to/your/file.exe"
```

All registration and launch commands require a regular user on ARM64 Linux.
The package recipe runs tests and installs the CLI and a freedesktop **Open With** entry.
Build with `makepkg` from this directory in the ARM build environment. Installing that package
is a separate owner decision. The app does not claim MIME defaults. File managers with
terminal support can use **Open With → Eyelinux App Import**. From a stable checkout, replace
`eyelinux-import` with `python3 -I -B eyeimport.py` in the commands below. A launcher stores
the script's absolute path, so register from the packaged location for continued use.

```sh
eyelinux-import open "$HOME/Downloads/Example.exe"
```

The prompt asks which kind of executable it is and waits for the literal word `add`. A
Windows installer needs setup mode. If choosing explicitly, use one of these examples
instead of the prompt.

```sh
eyelinux-import add "./Standalone.exe" --name "Sketch" --id sketch --icon "./trusted-icon.png"
eyelinux-import add "./Setup.exe" --name "Studio" --id studio --setup
eyelinux-import add "./Linux-aarch64.AppImage" --name "Example" --id example
eyelinux-import add "./VLC-3.dmg" --name "VLC for Linux" --id local-vlc --native
```

**Opening the resulting launcher executes code as the desktop user.** For an installer, open
it once and complete the vendor's setup. Select the main executable afterwards. The first
line only lists candidates. Use a relative path from the app's own Wine C drive.

```sh
eyelinux-import finish studio
eyelinux-import finish studio --exe 'Program Files/Studio/Studio.exe'
```

The same launcher now opens the selected app. To diagnose in a terminal, use
`eyelinux-import run studio`. If setup failed, deliberately retry with
`eyelinux-import run studio --retry-setup`. The importer marks setup as pending before
dispatch and refuses a normal repeat until a program has been selected. Some installers
continue in the background, so wait for the installer UI to finish first.

## Compatibility and limits

| File | Route | What still needs testing |
|---|---|---|
| Single-file x86 or x64 Windows PE | FEXInterpreter with guest Wine, private WINEPREFIX | Guest packages, graphics, desktop integration, setup and real applications on the M5. x86 needs a guest with 32-bit support. |
| AArch64 type 2 AppImage | Local copy marked executable | Runtime libraries and FUSE availability |
| Modern UDIF DMG | Filename hint, explicit link to a matching system Linux desktop entry through gio | No bundled Mac code runs. The match is a suggestion and the Linux app must already exist. Otherwise obtain a native ARM64 release from the vendor. |
| Drivers, DLLs, other machine types and unknown formats | Rejected | No arbitrary translation, DRM workarounds or compatibility promise |

For Windows, prepare a trusted x86-64 FEX root filesystem containing a runnable
`/usr/bin/wine`. The importer only checks the host launchers and page size. It cannot verify
the guest Wine path, its libraries or its ability to reach these files before launch. Keep
the imported files and prefix under a guest-visible home directory. Multi-file portable
programs and installers needing sidecars are outside this single-file workflow.

The automatic choice uses native 4 KiB pages if present, otherwise Aurora's
`userpages 4k` when the helper exists and `user4k=on` is already active, then
`muvm --emu=fex` if available. Set `--runtime muvm`, `--runtime userpages` or
`--runtime fex` to choose an eligible route. An unavailable route stops the import.
Do not change the boot line or install dependencies as part of a compatibility check.

**Data and updates.** Each app keeps its manifest, icon, private prefix and copied file
under `$XDG_DATA_HOME/eyelinux/apps/ID` and its menu entry under
`$XDG_DATA_HOME/applications` (default base `~/.local/share`). A trusted optional PNG may
be up to 1024×1024 and 2 MiB. The fallback is a generated monogram or the native themed icon.
Executable content is hashed on import and checked on launch. An app that updates its own
executable will require review and a fresh registration. No app overwrites another ID.
`eyelinux-import detach studio` removes only an unchanged menu entry and keeps the data
and ID reserved. There is no automatic purge. Wine prefixes separate settings, and both
Wine and FEX can access the user's files. Use only trusted programs.

**Observed here.** Eleven tests passed with synthetic data, including rejected headers,
unsupported hosts, runtime selection, icon limits, rollback, path containment, digest
mismatch, edited launchers and the installer lifecycle. The PKGBUILD passed shell syntax
and checksum checks. Building a package, menu discovery and launching real apps remain
unverified on the native machine.

## Design sources

* [Aurora ALARM](https://github.com/aurora-silicon/alarm-aurora),
  [FEX executables](https://wiki.fex-emu.com/index.php/Development:Setting_up_FEX),
  [muvm](https://github.com/AsahiLinux/muvm) and [Wine](https://manpages.debian.org/unstable/wine/wine.1.en.html)
  describe the runtime interfaces. Launches use argument arrays and a per-app prefix.
* [Microsoft PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format),
  [AppImage](https://docs.appimage.org/reference/specification.html) and
  [libmodi's UDIF notes](https://github.com/libyal/libmodi/blob/main/documentation/Mac%20OS%20disk%20image%20types.asciidoc)
  informed header inspection.
* [Darling's GUI limitations](https://docs.darlinghq.org/known-nonfunctional-software.html)
  make a direct Mac GUI route unreliable. Known Linux replacements are more useful here.
* [Freedesktop Exec syntax](https://specifications.freedesktop.org/desktop-entry/latest/exec-variables.html)
  governs launcher argument escaping. No input filename or user-visible display name is
  interpolated into a shell command.
