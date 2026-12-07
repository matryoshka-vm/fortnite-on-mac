<div align="center">

# Matryoshka VM

### Fortnite for PC, on a Mac – a hypervisor inside a hypervisor

**The Windows version of Fortnite – with Easy Anti-Cheat, Secure Boot and
memory integrity – running in a virtual machine on an Apple Silicon MacBook.**

![A Fortnite match in the Windows VM, next to the macOS Terminal on a MacBook Pro M4 Pro](docs/img/hero.jpg)

<sub>A real match, windowed next to the macOS Terminal (Apple M4 Pro, 24 GB). Player names blurred.</sub>

[![▶️ Watch the 1:29 video on YouTube](docs/img/video-thumb.jpg)](https://youtu.be/vJ2lgRTkhOQ)

▶️ **[Watch the video (1:29)](https://youtu.be/vJ2lgRTkhOQ)**

</div>

---

## In one minute

Fortnite left the Mac in 2020. The PC version needs things a Mac VM normally
cannot offer: Windows with **Secure Boot**, a **TPM**, and **memory
integrity** – a security feature that runs Windows' own hypervisor. On a Mac
that hypervisor has to run *inside* the virtual machine (nested
virtualization), and the game's graphics have to find their way from DirectX
to Apple's Metal.

This project makes all of that work, with free and open-source building
blocks:

- **QEMU** on Apple's Hypervisor.framework, with nested virtualization,
- **Windows 11 for ARM** with memory integrity switched on,
- **UTM's** GPU driver and Apple's **D3DMetal** for 3D graphics.

The result: **full DirectX 12 matches at 68 fps on average (1080p)** on a MacBook Pro M4 Pro.

> **No cheats, no tricks with the anti-cheat.** Easy Anti-Cheat runs
> unmodified and does its normal checks. Nothing here touches its files or
> the game.

## What works

| | |
|---|---|
| 🎮 DirectX 12, tuned settings, 1080p | **68 fps** on average over ~2 h of matches, 71 % of the time ≥ 60 fps, peaks up to 120 |
| 🖥️ DirectX 12 at the full Retina resolution (3456×2170) | about **45 fps** |
| ⚡ Performance mode, full match | **58.6 fps** on average, 92 % of the time ≥ 55 fps |
| 🛡️ Easy Anti-Cheat, Secure Boot, TPM 2.0, memory integrity | ✅ all on |
| 🔊 Sound and microphone (voice chat) | ✅ |
| 🎬 In-game videos and trailers | ⏳ not yet – our fix is with UTM ([utmapp/mesa#19](https://github.com/utmapp/mesa/pull/19)) |

Measured on one MacBook Pro M4 Pro with 24 GB. Other Macs: not tested yet.
The frame rate depends on the renderer and resolution you pick in the game.

![In a match: sunset over the island](docs/img/match.jpg)

## How it works

```mermaid
flowchart TD
    A["🎮 Fortnite (PC version, x64)"] --> B["Windows 11 for ARM<br/>+ memory integrity (Windows hypervisor)"]
    B --> C["QEMU on Apple Hypervisor.framework<br/>(nested virtualization)"]
    C --> D["UTM GPU driver → D3DMetal → Metal"]
    D --> E["🍎 Apple GPU"]
```

Getting there meant solving a few puzzles. The short version:

- **A freeze when joining a match.** Fortnite reads a table inside Windows'
  graphics libraries and never stopped reading on newer Windows Insider
  builds. It affects normal PCs on those builds too. Workaround: a handful of
  Microsoft-signed libraries from an older build.
- **A bug in Apple's own hypervisor.** In nested mode it ignored memory
  unmaps, so 3D graphics hung whenever DirectX 12 rebuilt its device. Our
  QEMU patch works around it by flushing the guest's address translations.
- **A stall once a minute.** A Windows security process restarted every
  minute, and each restart was very expensive inside a nested VM. Turning off
  one sub-feature fixed it – memory integrity itself stays on.
- **Freezes of several seconds.** The cause was on the Mac: a contacts sync
  loop. Switching contacts sync off fixed it.
- **Stutter from shader compiling**, **memory pressure**, **sound and
  microphone** – each one measured, explained and fixed.
- **In-game videos.** We wrote a video decoder for UTM's Windows GPU driver
  and sent it to UTM.

The full story with every measurement: **[docs/TECHNICAL.md](docs/TECHNICAL.md)**.

## Can I try it?

**Honest answer: not with one click yet.** Right now this is for people who
are comfortable with Terminal, building QEMU and setting up Windows by hand.

You need:

- a Mac with **M3 or newer** (nested virtualization needs it) – we tested
  only an **M4 Pro with 24 GB**,
- about **120 GB** of free disk space,
- **Windows 11 for ARM, Insider build 29708** (newer retail builds do not
  boot nested on Apple's hypervisor yet),
- your own Epic account.

A step-by-step guide is in progress, and it is the groundwork for a
**one-click installer** later on. The installer would fetch every part from
its original source (Microsoft, UTM, QEMU source plus our patches), so nothing
from other companies is shared here.

⭐ **Star or watch this repository** to hear when the guide and the installer
are ready.

## Questions

**Is this a cheat?**
No. It does not change the game or the anti-cheat. It only provides the
Windows environment the PC version asks for.

**Can I get banned?**
Epic has not said anything about running Fortnite in a VM like this. Easy
Anti-Cheat sees a normal Windows with all protections on. We have played
many matches on our account without problems, but we cannot promise anything
– use it at your own risk.

**Why not Parallels, CrossOver or Whisky?**
Easy Anti-Cheat in Fortnite requires memory integrity, which needs Windows'
own hypervisor running inside the VM. CrossOver and Whisky have no real
Windows underneath, and as far as we know Parallels cannot switch memory
integrity on with a Mac as the host.

**Will it get faster?**
Probably. The Apple GPU is the limit in DirectX 12 mode. Faster Macs (Max
chips, more memory) should do better. We have not tested one yet.

## Known limits

- Built on a Windows **Insider** build: Microsoft may pull it, and Windows
  Update may undo the library workaround.
- Easy Anti-Cheat sometimes times out on the first start. Starting again
  usually works.
- Very high graphics settings need more memory than 24 GB and can make
  Windows unstable. Use the recommended settings.
- Once in a while Windows stops with a hypervisor error; the start script
  restarts the VM by itself.
- In-game videos do not play yet (see above).
- Tested on one Mac only.

## What is in this repository

| Folder | What |
|---|---|
| `patches/qemu/` | our QEMU changes (GPL-2.0, like QEMU) |
| `patches/d3dmetal-native/` | changes to UTM's d3dmetal-native (MIT, like upstream) |
| `start-windows-hvci.zsh`, `hvci.command` | VM start script |
| `host-probe/` | Mac-side tools: control the VM, Fortnite settings, match report, live check |
| `guest-probe/` | Windows-side tools: display mode, stall watcher, timer tool, decoder test |
| `tools/` | analysis tools from the investigation |

Nothing from Microsoft, Apple, UTM or Epic is included – you get those from
their original sources. Details: [docs/TECHNICAL.md](docs/TECHNICAL.md).

## Thanks

This stands on the work of others: **QEMU** and the Hypervisor.framework
nested-virtualization series by Mohamed Mediouni, **UTM** and its Windows GPU
driver, Apple's **D3DMetal**, and Microsoft's **Windows on ARM** with its x64
emulation.

## About

A private project, built with a lot of patience and with AI assistance
(Claude). Not affiliated with Epic Games, Apple, Microsoft or UTM. Fortnite is
a trademark of Epic Games.

Licence: our scripts and tools are under the [MIT licence](LICENSE); the
patches follow the licence of the project they change.
