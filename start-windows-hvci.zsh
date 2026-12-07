#!/bin/zsh
# Start Windows 11 29708 (ARM64) with Secure Boot, VBS and memory integrity
# (HVCI) under QEMU with Apple Hypervisor.framework, nested virtualization and
# experimental VHE (tested on macOS 27.2.1, M4 Pro).
#
# Usage:  ./start-windows-hvci.zsh            (QEMU window, network on)
#         DISPLAY_MODE=none ./start-windows-hvci.zsh   (no window, e.g. for scripts)
# Options (environment): DISK_CACHE=none|writeback|… (qcow2 host cache mode;
#   none = no macOS page cache for the disk, frees memory for the VM), SMP (default 4: with the guest's hypervisor scheduler
#                         set to classic, 4 vCPUs boot fastest and Easy Anti-Cheat loads;
#                         more vCPUs wait longer on Hypervisor.framework's nested
#                         stage-2 lock), MEM (default 12G with GPU=1, else 8G; 16G
#                         tested; one 12G boot with SMP 8 started only 1 of 7
#                         secondary CPUs, 12G with SMP 4 is fine), NET=usb-net|none,
#                         DISPLAY_MODE=cocoa|none, FULLSCREEN=0|1 (1: macOS full screen),
#                         NESTED=1|0 (0: no hypervisor)
#                         GPU=1 (virtio-gpu for the Triton driver, see below)
#                         HVF_MLOCK_RAM=1|0 (GPU=1 only, default 1 since 2026-11-29; see TEST-NOTES)
#                         VHE=1|0 (nested: default 1; 0 = classic EL2, tests)
#                         MOUSE=absolute|relative (relative for games: free turning;
#                         switch a running VM with host-probe/mouse-mode.py)
#                         HVF_NESTED_S2_FLUSH=1|0 (GPU=1, nested: default 1, see TEST-NOTES)
#                         AUDIO=1|0 (default 1 since 2026-12-05: Intel HD Audio with
#                         a speaker+microphone codec on the Mac's default output and
#                         input via CoreAudio; AUDIO_OPTS=… -audiodev options, default
#                         small buffers for a smooth microphone, TEST-NOTES 2026-12-05;
#                         the guest also needs a 1 ms timer for the mic, see there;
#                         48 kHz both ways = the guest's format, no QEMU resampling)
#
# The VM lives in vm/windows-hvci (disk, Secure Boot variables, TPM state);
# VM_DIR=<dir> uses another VM directory with the same file names (tests).
# When Windows restarts, QEMU exits and this script starts it again (a fresh
# QEMU process per boot; warm resets in one process hit a firmware interrupt
# storm earlier). When Windows shuts down, the script ends.
#
# Everything below HVF_* is an experimental QEMU change in
# build/hvci-runtime (patch beside the binary); see TEST-NOTES.md, sections
# from "PMU emulation inside Hypervisor.framework" on.
set -e -o pipefail
root="${0:A:h}"
vm="${VM_DIR:-$root/vm/windows-hvci}"
if [[ "${GPU:-0}" == 1 ]]; then
  qemu="${QEMU_BINARY:-$root/build/hvci-runtime-gpu/qemu-system-aarch64}"
else
  qemu="${QEMU_BINARY:-$root/build/hvci-runtime/qemu-system-aarch64}"
fi
firmware="$root/deps/firmware-2026.08/usr/share/AAVMF"
swtpm="$root/deps/tpm-bottles/swtpm/0.10.2_1/bin/swtpm"

for f in "$vm/windows.qcow2" "$vm/uefi-vars.fd" "$qemu" "$swtpm"; do
  [[ -e "$f" ]] || { echo "Missing $f" >&2; exit 1; }
done
[[ -S "$vm/qmp.sock" ]] && pgrep -f "qemu-system.*$vm/qmp.sock" > /dev/null &&
  { echo "The VM is already running." >&2; exit 1; }

# Workarounds for gaps in Hypervisor.framework nested virtualization / QEMU HVF
# NESTED=0 starts the same VM without EL2 (no Windows hypervisor, so no VBS/HVCI)
# for comparisons; the workarounds below are only needed with nested virtualization.
if [[ "${NESTED:-1}" == 1 ]]; then
  export HVF_ADVERTISE_EL3=1        # Windows hypervisor needs ID_AA64PFR0_EL1.EL3
  export HVF_DEBUGVER=8             # ... and DebugVer >= 8
  export HVF_PMU_HOOK=emulate       # ... and >= 2 PMU event counters (framework has 0)
  export HVF_PMCR_N=2
  export HVF_PMCR_N_GUEST_ONLY=1
  export HVF_EXC_LOG=1              # installs the exception hooks used below
  export HVF_CMO_SKIP=1             # IC IVAU/DC CVAU fault on read-only stage-2 pages
  export HVF_TTBR1_EMU=1            # MRS/MSR TTBR1_EL2 UNDEF (boot manager, winload)
  export HVF_CLEAR_VTIMER=1         # stale EL1 timer before the hypervisor starts
  export HVF_GUEST_VTIMER_BRIDGE=1  # guest timer not evaluated while at EL2
  export HVF_NESTED_WFI_SPIN=1
  export HVF_KEEP_CNTKCTL=1         # CNTKCTL_EL1 lost on some vCPUs
  machine_virt=on accel_opts=hvf,x-vhe=on
  [[ "${VHE:-1}" == 0 ]] && accel_opts=hvf,x-vhe=off   # classic (non-VHE) EL2, tests only
else
  machine_virt=off accel_opts=hvf
fi
# USB network adapter as class EF/04/01 so Windows' inbox RNDIS driver binds
export QEMU_USBNET_WINDOWS_RNDIS=1

# ramfb resolution is chosen by the firmware from a fixed list and the
# PlatformConfig NVRAM variable. AAVMF_CODE.ms.hires.fd is AAVMF_CODE.ms.fd
# with the QemuRamfbDxe list changed to 1728x1116, 800x600, 3456x2234
# (FIRMWARE_CODE=AAVMF_CODE.ms.fd for the original). The QEMU window scales
# the picture to the window / full-screen size.
display_mode="${DISPLAY_MODE:-cocoa}"
# FULLSCREEN=1: the QEMU window opens in macOS full screen (also after a
# Windows restart); to leave it: Ctrl+Alt+G (free the mouse), pointer to
# the top edge, green window button or View menu.
fs_opt=""; [[ "${FULLSCREEN:-0}" == 1 ]] && fs_opt=",full-screen=on"
[[ "$display_mode" == cocoa ]] && display_mode="cocoa,zoom-to-fit=on,zoom-interpolation=on$fs_opt"
display=(-device ramfb -display "$display_mode")
# GPU=1: virtio-gpu with UTM's Neptune (DirectX forwarding for the signed
# Triton driver) and Venus (Vulkan); host side from UTM 5.0.9 in deps/utm-5.0.9.
# NPT_BACKEND=d3dmetal (Apple D3DMetal under Rosetta, D3D11+D3D12, default)
# or dxmt (DXMT, native arm64, D3D11 only).
if [[ "${GPU:-0}" == 1 ]]; then
  utm="$root/deps/utm-5.0.9"
  export RENDER_SERVER_EXEC_PATH="$utm/libexec/virgl_render_server"
  export NPT_BACKEND="${NPT_BACKEND:-d3dmetal}"
  # QEMU (arm64) probes the D3D12 library of its own architecture (DXMT, no
  # D3D12); the D3DMetal render server is x86_64, so report D3D12 explicitly.
  if [[ "$NPT_BACKEND" == d3dmetal ]]; then export NPT_CAPSET_D3D12="${NPT_CAPSET_D3D12:-1}"; fi
  export D3DMETAL_FRAMEWORK_PATH="$utm/Frameworks/D3DMetal.framework"
  export DYLD_FALLBACK_LIBRARY_PATH="$utm/lib"
  export DYLD_FALLBACK_FRAMEWORK_PATH="$utm/Frameworks"
  export VK_DRIVER_FILES="$utm/Resources/vulkan/icd.d/MoltenVK_icd.json"
  export ANGLE_DEFAULT_PLATFORM="${ANGLE_DEFAULT_PLATFORM:-metal}"  # CGL backend misplaces its drawable
  # 4 KiB stage-2 granule: Neptune ring/blob buffers are 4 KiB-aligned and
  # must be mapped directly (with 16 KiB they trap, and the guest hangs at sign-in)
  export HVF_IPA_GRANULE="${HVF_IPA_GRANULE:-4096}"
  # HVF_MLOCK_RAM=1 wires the guest RAM (mlock) against macOS compressing it.
  # On 2026-11-21 it made Neptune D3D contexts hang right after "created ring";
  # that no longer reproduces (TEST-NOTES 2026-11-29).
  # 2026-11-29: works with the current stack (NESTED=0 and HVCI) and removes the
  # macOS compressor churn in a match, so it is ON by default now. After a VM
  # with mlock exits, wait until vm_stat "wired" is back down (~10 s), or mlock
  # fails with EAGAIN ("Resource temporarily unavailable"; logged, VM runs unlocked).
  if [[ "${HVF_MLOCK_RAM:-1}" == 1 ]]; then export HVF_MLOCK_RAM=1; else unset HVF_MLOCK_RAM; fi
  # Hypervisor.framework keeps old pages in its nested shadow stage-2 after
  # hv_vm_unmap; virtio-gpu reuses BAR offsets at once (D3D12/D3D11 device
  # re-creation hung, e.g. Fortnite). QEMU injects TLBI VMALLS12E1IS at guest
  # EL2 after each unmap. HVF_NESTED_S2_FLUSH=0 turns it off.
  if [[ "${NESTED:-1}" == 1 && "${HVF_NESTED_S2_FLUSH:-1}" == 1 ]]; then export HVF_NESTED_S2_FLUSH=1; else unset HVF_NESTED_S2_FLUSH; fi
  gpu_display="${DISPLAY_MODE:-cocoa}"
  [[ "$gpu_display" == cocoa ]] && gpu_display="cocoa,gl=es,zoom-to-fit=on,zoom-interpolation=on$fs_opt"
  display=(-device "virtio-ramfb-gl,hostmem=${GPU_HOSTMEM:-8G},blob=true,venus=true,neptune=true"
           -display "$gpu_display")
fi
# Guest RAM: 12 GB with GPU=1 since 2026-11-29 (with 8 GB Windows ran out of
# free pages in a Fortnite match and its memory compression caused 1–2 s
# hitches; with 12 GB none ≥ 1 s, TEST-NOTES). 8 GB otherwise.
mem_default=8G
[[ "${GPU:-0}" == 1 ]] && mem_default=12G
pointer_dev=usb-tablet   # MOUSE=relative: usb-mouse for games (QEMU captures the pointer, Ctrl+Alt+G releases)
[[ "${MOUSE:-absolute}" == relative ]] && pointer_dev=usb-mouse
audio=()
audio_opts=${AUDIO_OPTS-timer-period=2000,in.buffer-length=5000,in.buffer-count=8,in.frequency=48000,out.frequency=48000}
[[ "${AUDIO:-1}" == 1 ]] && audio=(-audiodev "coreaudio,id=snd0${audio_opts:+,$audio_opts}"
  -device intel-hda,id=hda0 -device hda-micro,bus=hda0.0,audiodev=snd0)
net=(-nic none)
# SSH into the guest from the Mac only: host-probe/vm (127.0.0.1:2222 -> guest 22)
[[ "${NET:-usb-net}" == usb-net ]] && net=(-netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 -device usb-net,netdev=net0)

boot=0
while true; do
  boot=$((boot + 1))
  rm -f "$vm/tpm.sock" "$vm/qmp.sock"
  pkill -f "swtpm socket --tpm2 --tpmstate dir=$vm/tpm " 2>/dev/null && sleep 0.5 || true
  "$swtpm" socket --tpm2 --tpmstate "dir=$vm/tpm" --ctrl "type=unixio,path=$vm/tpm.sock" \
    --flags not-need-init --terminate --daemon --log "file=$vm/swtpm.log,level=2"
  for i in {1..50}; do [[ -S "$vm/tpm.sock" ]] && break; sleep 0.1; done
  echo "$(date '+%H:%M:%S') boot $boot"
  "$qemu" -name "Windows 11 HVCI (QEMU HVF)" \
    -machine virt,gic-version=3,virtualization=$machine_virt,acpi=on \
    -accel "$accel_opts" -cpu host -smp "${SMP:-4}" -m "${MEM:-$mem_default}" \
    -drive "if=pflash,format=raw,readonly=on,file=$firmware/${FIRMWARE_CODE:-AAVMF_CODE.ms.hires.fd}" \
    -drive "if=pflash,format=raw,file=$vm/uefi-vars.fd" \
    "${display[@]}" -device qemu-xhci -device usb-kbd -device "${pointer_dev}" \
    -chardev "socket,id=chrtpm,path=$vm/tpm.sock" \
    -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-tis-device,tpmdev=tpm0 \
    -drive "if=none,id=windows,file=$vm/windows.qcow2,format=qcow2,discard=unmap${DISK_CACHE:+,cache=$DISK_CACHE}" \
    -device nvme,drive=windows,serial=HVCI-WINDOWS,bootindex=1 \
    "${audio[@]}" "${net[@]}" -serial "file:$vm/serial.log" -monitor none \
    -qmp "unix:$vm/qmp.sock,server=on,wait=off" \
    -action reboot=shutdown \
    -trace arm_psci_call -d guest_errors -D "$vm/qemu-boot$boot.log" ${=QEMU_EXTRA_ARGS} && qrc=0 || qrc=$?
  echo "$(date '+%H:%M:%S') QEMU exit code $qrc"
  # PSCI SYSTEM_RESET (0x84000009) = Windows restart -> boot again; otherwise stop
  if grep -q 'x0=0x0000000084000009' "$vm/qemu-boot$boot.log" 2>/dev/null; then
    echo "$(date '+%H:%M:%S') Windows restarted"
    continue
  fi
  echo "$(date '+%H:%M:%S') Windows shut down"
  break
done
