// hvf-shadow-cost: what does a guest-hypervisor TLB flush cost a nested guest
// under Hypervisor.framework? (2026-11-30)
//
// Guest EL2 gives its EL1 guest an identity stage-2: IPA 0..1 GiB as one block
// (code, tables), IPA 1..2 GiB (data) mapped as one 1 GiB block, 2 MiB blocks
// or 4 KiB pages. EL1 (stage-1 off, HCR.DC=1) touches one word per 4 KiB page
// of N MiB, timed with CNTVCT, then HVC -> EL2 -> SMC to the host, which
// records the time and chooses the flush the EL2 code runs before ERET:
//   0 none, 1 TLBI VMALLS12E1IS, 2 TLBI VMALLE1IS, 3 TLBI IPAS2E1IS (1 page)
//   + VMALLE1IS
// Build: clang -O1 -o hvf-shadow-cost hvf-shadow-cost.c -framework Hypervisor
//        codesign -s - --entitlements ent.plist -f hvf-shadow-cost
// Usage: ./hvf-shadow-cost <host_granule 4096|16384> <s2 1g|2m|4k> <MiB>
#include <Hypervisor/Hypervisor.h>
#include <sys/mman.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <dlfcn.h>

#define GPA_EL2  0x10000ull     /* el2 entry, vectors at +0x800 */
#define GPA_EL1  0x20000ull
#define GPA_S2   0x1000000ull   /* 16 MiB: S2 tables, 4 MiB */
#define S2_SIZE  0x400000ull
#define GPA_DATA 0x40000000ull
#define DATA_MAX 0x80000000ull   /* 2 GiB: IPA 1..3 GiB */

__attribute__((naked)) static void el2_entry(void) {
    __asm__ volatile(
        "msr vtcr_el2, x13\n msr vttbr_el2, x14\n"   /* set by the host (L1 or L0 start) */
        "movz x2, #0x0800\n movk x2, #0x1, lsl #16\n msr vbar_el2, x2\n"
        "movz x2, #0x1001\n movk x2, #0x8000, lsl #16\n msr hcr_el2, x2\n"   /* VM | DC | RW */
        "isb\n dsb ishst\n tlbi vmalls12e1is\n dsb ish\n isb\n"
        "movz x2, #0x0000\n movk x2, #0x2, lsl #16\n msr elr_el2, x2\n"
        "mov x2, #0x3c5\n msr spsr_el2, x2\n"
        "isb\n eret\n");
}
/* lower EL sync (HVC from EL1): report to host, then flush as told in x9 */
__attribute__((naked)) static void el2_lower_sync(void) {
    __asm__ volatile(
        "smc #3\n"
        "cmp x9, #1\n b.ne 1f\n dsb ishst\n tlbi vmalls12e1is\n dsb ish\n isb\n eret\n"
        "1: cmp x9, #2\n b.ne 2f\n dsb ishst\n tlbi vmalle1is\n dsb ish\n isb\n eret\n"
        "2: cmp x9, #3\n b.ne 3f\n dsb ishst\n tlbi ipas2e1is, x8\n dsb ish\n tlbi vmalle1is\n dsb ish\n isb\n"
        "3: cmp x9, #4\n b.ne 4f\n dsb ishst\n tlbi ipas2e1is, x8\n dsb ish\n isb\n eret\n"
        "4: cmp x9, #5\n b.ne 5f\n dsb ishst\n tlbi ipas2le1is, x8\n dsb ish\n isb\n eret\n"
        "5: cmp x9, #6\n b.ne 6f\n str x7, [x6]\n dsb ish\n tlbi vmalls12e1is\n dsb ish\n isb\n eret\n"
        "6: cmp x9, #7\n b.ne 7f\n str x7, [x6]\n dsb ish\n isb\n eret\n"
        "7: cmp x9, #8\n b.ne 8f\n str x7, [x6]\n dsb ish\n tlbi ipas2e1is, x8\n dsb ish\n tlbi vmalle1is\n dsb ish\n isb\n eret\n"
        "8: eret\n");
}
__attribute__((naked)) static void el2_cur_sync(void) {
    __asm__ volatile("mrs x3, esr_el2\n mrs x4, far_el2\n mrs x5, elr_el2\n smc #2\n b .\n");
}
/* x0 = base, x1 = pages, x5 = 4096 */
__attribute__((naked)) static void el1_code(void) {
    __asm__ volatile(
        "0: isb\n mrs x10, cntvct_el0\n mov x2, x0\n mov x3, x1\n"
        "1: ldr x4, [x2]\n add x2, x2, x5\n subs x3, x3, #1\n b.ne 1b\n"
        "isb\n mrs x11, cntvct_el0\n ldr x12, [x0]\n hvc #0\n b 0b\n");
}

static void *gmap(uint64_t gpa, uint64_t size, hv_memory_flags_t f)
{
    void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0);
    memset(p, 0, size);
    if (mlock(p, size)) perror("mlock");
    if (hv_vm_map(p, gpa, size, f)) { printf("map %#llx failed\n", gpa); exit(1); }
    return p;
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc < 4) { puts("usage: hvf-shadow-cost <4096|16384> <1g|2m|4k> <MiB>"); return 1; }
    uint32_t gran = atoi(argv[1]); const char *mode = argv[2]; uint64_t mib = atoll(argv[3]);
    hv_vm_config_t cfg = hv_vm_config_create();
    if (hv_vm_config_set_el2_enabled(cfg, true)) { puts("EL2 not supported"); return 1; }
    if (getenv("VHE")) { hv_return_t (*f)(hv_vm_config_t, bool) = dlsym(RTLD_DEFAULT, "_hv_vm_config_set_vhe_enabled"); printf("vhe: %d\n", f ? f(cfg, true) : -1); }
    if (hv_vm_config_set_ipa_granule(cfg, gran == 4096 ? HV_IPA_GRANULE_4KB : HV_IPA_GRANULE_16KB))
        printf("set_ipa_granule(%u) failed\n", gran);
    if (getenv("IPA")) printf("ipa size %s: %d\n", getenv("IPA"), hv_vm_config_set_ipa_size(cfg, atoi(getenv("IPA"))));
    { uint32_t mx = 0; hv_vm_config_get_max_ipa_size(&mx); printf("max ipa size %u\n", mx); }
    if (hv_vm_create(cfg)) { puts("hv_vm_create failed"); return 1; }

    uint8_t *el2 = gmap(GPA_EL2, 0x4000, HV_MEMORY_READ | HV_MEMORY_EXEC);
    memcpy(el2, (void *)el2_entry, 0x80);
    memcpy(el2 + 0x800 + 0x200, (void *)el2_cur_sync, 0x20);
    memcpy(el2 + 0x800 + 0x400, (void *)el2_lower_sync, 0x180);
    uint8_t *el1 = gmap(GPA_EL1, 0x4000, HV_MEMORY_READ | HV_MEMORY_EXEC);
    memcpy(el1, (void *)el1_code, 0x50);
    uint64_t *s2 = gmap(GPA_S2, S2_SIZE, HV_MEMORY_READ | HV_MEMORY_WRITE);
    const uint64_t BLK = 0x7fd, PAGE = 0x7ff;   /* AF, ISH, S2AP RW, normal WB */
    s2[0] = 0x00000000 | BLK;                   /* L1[0]: IPA 0..1G block */
    s2[2] = (GPA_DATA + 0x40000000ull) | BLK;   /* L1[2]: IPA 2..3G block (flush target only) */
    uint64_t *l2 = s2 + 512;                     /* GPA_S2 + 0x1000 */
    if (!strcmp(mode, "1g")) {
        s2[1] = GPA_DATA | BLK;
    } else {
        s2[1] = (GPA_S2 + 0x1000) | 3;
        for (int i = 0; i < 512; i++) {
            uint64_t pa = GPA_DATA + ((uint64_t)i << 21);
            if (!strcmp(mode, "2m")) l2[i] = pa | BLK;
            else {
                uint64_t l3gpa = GPA_S2 + 0x2000 + ((uint64_t)i << 12);
                uint64_t *l3 = s2 + ((l3gpa - GPA_S2) >> 3);
                l2[i] = l3gpa | 3;
                for (int j = 0; j < 512; j++) l3[j] = (pa + ((uint64_t)j << 12)) | PAGE;
            }
        }
    }
    /* CHUNK_MB=n: hand the data region to HVF as several hv_vm_map calls */
    {
        uint64_t chunk = getenv("CHUNK_MB") ? strtoull(getenv("CHUNK_MB"), 0, 0) << 20 : DATA_MAX;
        uint8_t *p = mmap(NULL, DATA_MAX, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0);
        memset(p, 0, DATA_MAX); mlock(p, DATA_MAX);
        for (uint64_t o = 0; o < DATA_MAX; o += chunk)
            if (hv_vm_map(p + o, GPA_DATA + o, chunk, HV_MEMORY_READ | HV_MEMORY_WRITE)) { puts("chunk map failed"); return 1; }
        *(uint64_t *)p = 0xAAAA; *(uint64_t *)(p + 0x200000) = 0xBBBB;
        printf("data mapped in %llu chunk(s) of %llu MiB\n", DATA_MAX / chunk, chunk >> 20);
    }

    hv_vcpu_t cpu; hv_vcpu_exit_t *ex;
    hv_vcpu_config_t vcfg = hv_vcpu_config_create();
    if (getenv("TLBIWA")) {
        hv_return_t (*f)(hv_vcpu_config_t, bool) = dlsym(RTLD_DEFAULT, "_hv_vcpu_config_set_tlbi_workaround_enabled");
        if (!f) f = dlsym(RTLD_DEFAULT, "hv_vcpu_config_set_tlbi_workaround_enabled");
        printf("tlbi workaround: %d\n", f ? f(vcfg, true) : -1);
    }
    if (hv_vcpu_create(&cpu, &ex, vcfg)) { puts("vcpu failed"); return 1; }
    hv_vcpu_set_reg(cpu, HV_REG_PC, GPA_EL2);
    hv_vcpu_set_reg(cpu, HV_REG_CPSR, 0x3c9);
    hv_vcpu_set_reg(cpu, HV_REG_X0, GPA_DATA);
    hv_vcpu_set_reg(cpu, HV_REG_X1, mib * 256);
    hv_vcpu_set_reg(cpu, HV_REG_X5, 4096);
    if (getenv("L0")) {   /* 48-bit IPA, walk starts at level 0 (L0[0] -> the L1 table) */
        s2[0x300000 / 8] = GPA_S2 | 3;
        hv_vcpu_set_reg(cpu, HV_REG_X13, 0x80023598); hv_vcpu_set_reg(cpu, HV_REG_X14, GPA_S2 + 0x300000);
        puts("guest S2: 48-bit IPA, start level 0");
    } else {
        hv_vcpu_set_reg(cpu, HV_REG_X13, 0x80003560); hv_vcpu_set_reg(cpu, HV_REG_X14, GPA_S2);
    }
    hv_vcpu_set_reg(cpu, HV_REG_X8, getenv("X8") ? strtoull(getenv("X8"), 0, 16) : GPA_DATA >> 12);
    hv_vcpu_set_reg(cpu, HV_REG_X9, 0);
    /* plan: flush to run after iteration i (affects i+1) */
    const int *plan_p; int n;
    static const int plan[] = { 0, 0, 0, 1, 1, 0, 2, 2, 0, 3, 3, 0, 4, 4, 0, 5, 5, 0 };
    static const int plan_corr[] = { 0, 0, 6, 0, 6, 0, 8, 0, 6, 0 };
    if (getenv("CORR")) { plan_p = plan_corr; n = sizeof plan_corr / sizeof plan_corr[0]; }
    static const char *fn[] = { "none", "VMALLS12E1IS", "VMALLE1IS", "IPAS2E1IS+VMALLE1IS", "IPAS2E1IS only", "IPAS2LE1IS only", "EL2 rewrites S2 + VMALLS12E1IS", "EL2 rewrites S2, no TLBI", "EL2 rewrites S2 + IPAS2E1IS+VMALLE1IS" };
    if (!getenv("CORR")) { plan_p = plan; n = sizeof plan / sizeof plan[0]; }
    printf("host granule %u, guest S2 %s, %llu MiB (%llu pages)\n", gran, mode, mib, mib * 256);
    int prev = -1;
    for (int it = 0; it <= n; ) {
        hv_return_t r = hv_vcpu_run(cpu);
        if (r) { printf("run failed %#x\n", r); return 1; }
        if (ex->reason != HV_EXIT_REASON_EXCEPTION) continue;
        uint64_t esr = ex->exception.syndrome; unsigned ec = esr >> 26, imm = esr & 0xffff;
        if (it == 0 && getenv("L0")) { uint64_t e2, f2; hv_vcpu_get_sys_reg(cpu, HV_SYS_REG_ESR_EL2, &e2); hv_vcpu_get_sys_reg(cpu, HV_SYS_REG_FAR_EL2, &f2); printf("  guest ESR_EL2 %#llx FAR_EL2 %#llx\n", e2, f2); }
        if (ec == 0x18) { uint64_t pc; hv_vcpu_get_reg(cpu, HV_REG_PC, &pc); printf("  sysreg trap esr %#llx pc %#llx\n", esr, pc); hv_vcpu_set_reg(cpu, HV_REG_PC, pc + 4); continue; }
        if (ec != 0x17 || imm != 3) {
            uint64_t x3, x4, x5; hv_vcpu_get_reg(cpu, HV_REG_X3, &x3); hv_vcpu_get_reg(cpu, HV_REG_X4, &x4); hv_vcpu_get_reg(cpu, HV_REG_X5, &x5);
            printf("unexpected exit ec %#x imm %u (esr %#llx far %#llx elr %#llx)\n", ec, imm, x3, x4, x5); return 1;
        }
        uint64_t t0, t1, pc; hv_vcpu_get_reg(cpu, HV_REG_X10, &t0); hv_vcpu_get_reg(cpu, HV_REG_X11, &t1);
        double ms = (t1 - t0) / 24000.0;
        uint64_t x12; hv_vcpu_get_reg(cpu, HV_REG_X12, &x12);
        printf("  iter %2d after %-20s %9.3f ms  %7.3f us/page  [IPA 0x40000000] = %#llx\n", it,
               prev < 0 ? "(first touch)" : fn[prev], ms, ms * 1000.0 / (mib * 256), x12);

        int f = it < n ? plan_p[it] : 0; prev = f;
        /* correctness: the store moves the first 2 MiB block between PA +0 (0xAAAA) and +2 MiB (0xBBBB) */
        { static int cur; if (f >= 6) { cur ^= 1; printf("  -> EL2 maps IPA 0x40000000 to marker %s\n", cur ? "0xbbbb" : "0xaaaa"); }
          hv_vcpu_set_reg(cpu, HV_REG_X6, GPA_S2 + 0x1000); hv_vcpu_set_reg(cpu, HV_REG_X7, (GPA_DATA + (cur ? 0x200000ull : 0)) | 0x7fd); }
        hv_vcpu_set_reg(cpu, HV_REG_X9, f);
        hv_vcpu_get_reg(cpu, HV_REG_PC, &pc); hv_vcpu_set_reg(cpu, HV_REG_PC, pc + 4);
        it++;
    }
    return 0;
}
