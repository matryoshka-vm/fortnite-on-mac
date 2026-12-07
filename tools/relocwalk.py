# Simulate the reloc-table walk seen in Fortnite's hang (stop only at a block
# whose VirtualAddress is 0, ignore the directory size) on a PE file.
import struct, sys
for path in sys.argv[1:]:
    b = open(path, 'rb').read()
    pe = struct.unpack_from('<I', b, 0x3c)[0]; ns = struct.unpack_from('<H', b, pe+6)[0]
    optsz = struct.unpack_from('<H', b, pe+20)[0]; opt = pe + 24
    rr, rs = struct.unpack_from('<II', b, opt + 112 + 5*8)
    secs = []
    for i in range(ns):
        o = opt + optsz + 40*i
        name = b[o:o+8].rstrip(b'\0').decode(); vs, va, rsz, rp = struct.unpack_from('<IIII', b, o+8)
        secs.append((name, va, vs, rp, rsz))
    def f(rva):
        for n, va, vs, rp, rsz in secs:
            if va <= rva < va + max(vs, rsz): return rva - va + rp, (n, va, vs, rp, rsz)
        return None, None
    ver = struct.unpack_from('<HHHH', b, 0)  # dummy
    fo, sec = f(rr)
    print("%s: reloc dir rva 0x%x size 0x%x (ends 0x%x), section %s va 0x%x vsize 0x%x rawsize 0x%x"
          % (path.split('/')[-1], rr, rs, rr+rs, sec[0], sec[1], sec[2], sec[4]))
    cur, n = rr, 0
    while True:
        fo, s = f(cur)
        if fo is None or fo + 8 > len(b):
            print("  walk leaves the file/sections at rva 0x%x after %d blocks" % (cur, n)); break
        va, sz = struct.unpack_from('<II', b, fo)
        if cur >= rr + rs and n < 200:
            print("  past dir end: rva 0x%x va 0x%x size 0x%x" % (cur, va, sz))
        if va == 0:
            print("  -> terminates at rva 0x%x (VirtualAddress 0) after %d blocks" % (cur, n)); break
        if sz == 0:
            print("  -> INFINITE LOOP at rva 0x%x (va 0x%x, size 0) after %d blocks" % (cur, va, n)); break
        cur += sz; n += 1
        if n > 100000: print("  too many"); break
