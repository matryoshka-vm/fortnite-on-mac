# How it works – the technical story

This is the detailed version of the [README](../README.md). Every number comes from measurements on one MacBook Pro M4 Pro (24 GB).

## How it fits together

```
Fortnite (x64, runs under Windows' Prism emulation)
  → Windows 11 ARM64 + Windows hypervisor (HVCI) — nested
  → QEMU 11 + Apple Hypervisor.framework (nested virtualization, VHE)
  → virtio-gpu → UTM's Windows GPU driver ("Triton") → UTM render server
  → D3DMetal → Metal → Apple GPU
```

## The problems we had to solve (short version)

1. **Nested virtualization on HVF**: QEMU's experimental VHE series plus our
   fixes (stage-2 flush after unmap, 4 KiB IPA granule for the GPU ring
   buffers, memory locking, thread priorities).
2. **Fortnite froze when joining a match**: the game walks a DLL's relocation
   table until a zero entry and ignores the table size. Newer Windows Insider
   DLLs place another table right after it, so the walk never ends (affects
   x64 PCs on those builds too, not only VMs). Workaround: 13 Microsoft-signed
   DirectX/input DLLs from build 29680. `tools/relocwalk.py` checks any DLL.
3. **A stall once per minute**: Windows' credential isolation process (LsaIso)
   is restarted every minute and each restart flushes the nested address
   space — very expensive under HVF. Fix: turn off VBS key protection
   (`DeviceGuard\Scenarios\KeyGuard Disable=1`); memory integrity stays on.
4. **Multi-second freezes**: a Mac contacts-sync loop (iCloud / Google
   account) ate memory every ~77 s. Fix: turn Contacts sync off on the Mac.
5. **Shader compile hitches**: every guest app shared the same few D3DMetal
   shader cache slots, so Fortnite often got a cold one. Fix: one cache folder
   per guest app (patch for UTM's d3dmetal-native).
6. **Memory**: 12 GB guest RAM, locked on the Mac, High Power mode;
   large reserved GPU buffers made sparse on the Mac side (8 GB → small).
7. **Sound and microphone**: QEMU's CoreAudio backend gained microphone
   capture and now follows a change of the Mac's output device (it retries
   the start for up to 10 s; before, sound stopped after plugging in
   headphones). Both directions run at 48 kHz like Windows, so QEMU does not
   resample. Windows must run with a 1 ms timer or it loses about a third of
   the microphone data (`GlobalTimerResolutionRequests=1`, `guest-probe/timer-res.cs`).
   A "robot voice" for your friends most likely comes from short VM-wide
   pauses; the audio data itself arrives complete (`host-probe/live-watch.py` shows both per minute).
8. **Frozen picture while sound and game go on**: after a Metal "GPU hang"
   macOS ignores every further GPU command of that render process. If it is
   the Windows compositor's (dwm.exe), the screen freezes. Restarting dwm
   brings the picture back without a reboot; `host-probe/dwm-rescue.py`
   watches the QEMU log and does it automatically.
9. **Fortnite videos / trailers do not play** (Epic-side, open): there is no
   hardware video decoding in the VM, so Unreal's Electra player falls back to
   the Windows software H.264 decoder and allocates plain 1-D output buffers.
   With the DirectX 12 renderer its default output path then asks those
   buffers for a 2-D interface they do not have ("Failed to get 2d buffer from
   buffer", 0x80004002) and stops. Unreal has a console variable for an older
   path that works, but the shipping game does not apply console variables
   from the user's `Engine.ini`, and the command-line overrides are compiled
   out of shipping builds (checked 2026-12-06). This affects any Windows PC
   without H.264 hardware decoding, not only this VM. Fixes: Epic (fall back
   to `IMFMediaBuffer::Lock` when the 2-D interface is missing) or a video
   decoder in the GPU driver. We wrote the second one: a D3D11 H.264 decoder
   in UTM's guest driver, bit-exact against ffmpeg, submitted to UTM as
   [utmapp/mesa#19](https://github.com/utmapp/mesa/pull/19). Easy Anti-Cheat
   only accepts the signed driver, so videos work once UTM ships it.


## Repository layout

| Path | What |
|---|---|
| `patches/qemu/` | our changes, against Patchew tag `patchew/20260904043742.96613-1-mohamed@unpredictable.fr` (commit `fa39ee7736`) — GPL-2.0 like QEMU |
| `patches/d3dmetal-native/` | changes to UTM's d3dmetal-native (commit `af1ee17`) — MIT like upstream |
| `start-windows-hvci.zsh`, `hvci.command` | VM start (all options in the script header) |
| `host-probe/` | Mac-side tools: SSH control, Fortnite settings from outside, match report, shader cache snapshots, memory log, live check while playing (`live-watch.py`), automatic picture rescue (`dwm-rescue.py`) |
| `guest-probe/` | Windows-side scripts (display mode, debug output listener, stall watcher, 1 ms timer tool, Media Foundation decoder test, …) |
| `tools/` | `relocwalk.py`, HVF nested TLB-flush cost benchmark |

Nothing from Microsoft, Apple, UTM or Epic is included. You get those from
their original sources.

