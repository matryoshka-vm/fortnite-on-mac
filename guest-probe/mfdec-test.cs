// mfdec-test: drive the Microsoft H.264 decoder MFT the way a game's video
// player does and report what kind of output buffers it delivers.
// Build (guest): csc /platform:x64 /unsafe /out:C:\Users\Public\mfdec-test.exe mfdec-test.cs
// Run:  mfdec-test.exe <file.h264 (Annex B)> <mode> [log]
//   mode sw-mem : no D3D device, caller allocates 1-D memory buffers
//        sw-2d  : no D3D device, caller allocates 2-D buffers
//        d3d11  : D3D11 device manager handed to the decoder (DXVA path);
//                 also reports the D3D11 video decoder profiles of the GPU
// Background (2026-12-05): Fortnite's video player (Electra) fails with
// "Failed to get 2d buffer from buffer" 0x80004002 = the decoder's output
// buffer does not implement IMF2DBuffer.
using System;
using System.IO;
using System.Runtime.InteropServices;

static class P
{
    // ---- raw vtable helpers -------------------------------------------------
    static IntPtr Fn(IntPtr o, int i) { return Marshal.ReadIntPtr(Marshal.ReadIntPtr(o), i * IntPtr.Size); }
    static T D<T>(IntPtr o, int i) where T : class { return Marshal.GetDelegateForFunctionPointer(Fn(o, i), typeof(T)) as T; }
    delegate int F_0(IntPtr t);
    delegate int F_g_u4(IntPtr t, ref Guid k, int v);
    delegate int F_g_u8(IntPtr t, ref Guid k, long v);
    delegate int F_g_g(IntPtr t, ref Guid k, ref Guid v);
    delegate int F_g_outu4(IntPtr t, ref Guid k, out int v);
    delegate int F_g_outu8(IntPtr t, ref Guid k, out long v);
    delegate int F_g_outg(IntPtr t, ref Guid k, out Guid v);
    delegate int F_u4_u4_outp(IntPtr t, int a, int b, out IntPtr p);
    delegate int F_u4_p_u4(IntPtr t, int a, IntPtr p, int f);
    delegate int F_u4_outinfo(IntPtr t, int a, out OutInfo i);
    delegate int F_u4_p(IntPtr t, int a, IntPtr p);
    delegate int F_outp(IntPtr t, out IntPtr p);
    delegate int F_u4_outp(IntPtr t, int a, out IntPtr p);
    delegate int F_p(IntPtr t, IntPtr p);
    delegate int F_u8(IntPtr t, long v);
    delegate int F_outu4(IntPtr t, out int v);
    delegate int F_lock(IntPtr t, out IntPtr p, out int max, out int cur);
    delegate int F_u4(IntPtr t, int v);
    delegate int F_proc_out(IntPtr t, int flags, int n, [In, Out] OutBuf[] b, out int status);
    delegate int F_reset(IntPtr t, IntPtr dev, int token);
    delegate int F_qi(IntPtr t, ref Guid iid, out IntPtr p);
    delegate int F_u4ret(IntPtr t);

    [StructLayout(LayoutKind.Sequential)] public struct OutInfo { public int flags, size, align; }
    [StructLayout(LayoutKind.Sequential)] public struct OutBuf { public int id; public IntPtr sample; public int status; public IntPtr events; }

    [DllImport("mfplat.dll")] static extern int MFStartup(int ver, int flags);
    [DllImport("mfplat.dll")] static extern int MFCreateMediaType(out IntPtr t);
    [DllImport("mfplat.dll")] static extern int MFCreateSample(out IntPtr s);
    [DllImport("mfplat.dll")] static extern int MFCreateMemoryBuffer(int len, out IntPtr b);
    [DllImport("mfplat.dll")] static extern int MFCreate2DMediaBuffer(int w, int h, int fourcc, bool bottomUp, out IntPtr b);
    [DllImport("mfplat.dll")] static extern int MFCreateDXGIDeviceManager(out int token, out IntPtr mgr);
    [DllImport("ole32.dll")] static extern int CoInitializeEx(IntPtr r, int f);
    [DllImport("ole32.dll")] static extern int CoCreateInstance(ref Guid clsid, IntPtr outer, int ctx, ref Guid iid, out IntPtr o);
    [DllImport("d3d11.dll")] static extern int D3D11CreateDevice(IntPtr adapter, int type, IntPtr sw, int flags, IntPtr levels, int n, int sdk, out IntPtr dev, out int level, out IntPtr ctx);

    static Guid MT_MAJOR = new Guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f");
    static Guid MT_SUBTYPE = new Guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5");
    static Guid MT_FRAME_SIZE = new Guid("1652c33d-d6b2-4012-b834-72030849a37d");
    static Guid VIDEO = new Guid("73646976-0000-0010-8000-00AA00389B71");
    static Guid H264 = new Guid("34363248-0000-0010-8000-00AA00389B71");
    static Guid NV12 = new Guid("3231564E-0000-0010-8000-00AA00389B71");
    static Guid D3D11_AWARE = new Guid("206b4fc8-fcf9-4c51-afe3-9764369e33a0");
    static Guid IID_2D = new Guid("7DC9D5F9-9ED9-44ec-9BBF-0600BB589FBB");
    static Guid IID_2D2 = new Guid("33ae5ea6-4316-436f-8ddd-d73d22f829ec");
    static Guid IID_DXGI = new Guid("e7174cfa-1c9e-48b1-8866-626226bfc258");
    static Guid IID_XFORM = new Guid("bf94c121-5b05-4e6f-8000-ba598961414d");
    static Guid IID_VIDEODEV = new Guid("10EC4D5B-975A-4689-B9E4-D0AAC30FE333");
    static Guid IID_MT10 = new Guid("9B7E4E00-342C-4106-A19F-4F2704F689F0");
    static Guid CLSID_H264 = new Guid("62CE7E72-4C71-4d20-B15D-452831A87D9D");

    static TextWriter log;
    static void W(string s) { Console.WriteLine(s); if (log != null) { log.WriteLine(s); log.Flush(); } }
    static string H(int hr) { return "0x" + hr.ToString("x8"); }
    static bool Has(IntPtr o, Guid iid)
    {
        IntPtr p; Guid g = iid;
        int hr = D<F_qi>(o, 0)(o, ref g, out p);
        if (hr == 0) Marshal.Release(p);
        return hr == 0;
    }

    static IntPtr transform;
    static int width = 1920, height = 1080;

    static bool PickNv12()
    {
        for (int i = 0; ; i++)
        {
            IntPtr mt;
            int hr = D<F_u4_u4_outp>(transform, 14)(transform, 0, i, out mt);
            if (hr != 0) { W("no NV12 output type (" + H(hr) + ")"); return false; }
            Guid sub; D<F_g_outg>(mt, 10)(mt, ref MT_SUBTYPE, out sub);
            if (sub == NV12)
            {
                long fs; if (D<F_g_outu8>(mt, 8)(mt, ref MT_FRAME_SIZE, out fs) == 0) { width = (int)(fs >> 32); height = (int)(fs & 0xffffffff); }
                hr = D<F_u4_p_u4>(transform, 16)(transform, 0, mt, 0);
                W("output type NV12 " + width + "x" + height + ": SetOutputType " + H(hr));
                Marshal.Release(mt);
                return hr == 0;
            }
            Marshal.Release(mt);
        }
    }

    [MTAThread]
    static int Main(string[] a)
    {
        if (a.Length < 2) { Console.WriteLine("usage: mfdec-test <file.h264> <sw-mem|sw-2d|d3d11> [log]"); return 2; }
        if (a.Length > 2) log = new StreamWriter(a[2], true);
        string mode = a[1];
        W("== mfdec-test " + mode + " " + DateTime.Now.ToString("HH:mm:ss") + " (" + (IntPtr.Size * 8) + "-bit process)");
        CoInitializeEx(IntPtr.Zero, 0);
        W("MFStartup " + H(MFStartup(0x20070, 0)));
        Guid clsid = CLSID_H264, iid = IID_XFORM;
        int hr = CoCreateInstance(ref clsid, IntPtr.Zero, 1, ref iid, out transform);
        W("create Microsoft H264 decoder MFT " + H(hr));
        if (hr != 0) return 1;

        if (mode == "d3d11")
        {
            IntPtr dev, ctx; int level;
            hr = D3D11CreateDevice(IntPtr.Zero, 1, IntPtr.Zero, 0x800 | 0x20, IntPtr.Zero, 0, 7, out dev, out level, out ctx);
            W("D3D11CreateDevice(VIDEO_SUPPORT) " + H(hr) + " level 0x" + level.ToString("x"));
            if (hr != 0) return 1;
            IntPtr vdev; Guid g = IID_VIDEODEV;
            hr = D<F_qi>(dev, 0)(dev, ref g, out vdev);
            W("ID3D11VideoDevice " + H(hr) + (hr == 0 ? ", video decoder profiles: " + D<F_u4ret>(vdev, 11)(vdev) : ""));
            IntPtr mt10; g = IID_MT10;
            if (D<F_qi>(dev, 0)(dev, ref g, out mt10) == 0) D<F_u4>(mt10, 5)(mt10, 1);
            int token; IntPtr mgr;
            hr = MFCreateDXGIDeviceManager(out token, out mgr); W("MFCreateDXGIDeviceManager " + H(hr));
            hr = D<F_reset>(mgr, 7)(mgr, dev, token); W("ResetDevice " + H(hr));
            IntPtr attrs; D<F_outp>(transform, 8)(transform, out attrs);
            int aware = -1; if (attrs != IntPtr.Zero) D<F_g_outu4>(attrs, 7)(attrs, ref D3D11_AWARE, out aware);
            W("decoder MF_SA_D3D11_AWARE = " + aware);
            hr = D<F_u4_p>(transform, 23)(transform, 2 /*SET_D3D_MANAGER*/, mgr);
            W("ProcessMessage(SET_D3D_MANAGER) " + H(hr));
        }

        IntPtr inType; MFCreateMediaType(out inType);
        D<F_g_g>(inType, 24)(inType, ref MT_MAJOR, ref VIDEO);
        D<F_g_g>(inType, 24)(inType, ref MT_SUBTYPE, ref H264);
        D<F_g_u8>(inType, 22)(inType, ref MT_FRAME_SIZE, ((long)1920 << 32) | 1080);
        hr = D<F_u4_p_u4>(transform, 15)(transform, 0, inType, 0); W("SetInputType H264 " + H(hr));
        if (!PickNv12()) return 1;
        OutInfo oi; D<F_u4_outinfo>(transform, 7)(transform, 0, out oi);
        W("output stream info: flags 0x" + oi.flags.ToString("x") + " size " + oi.size + " (PROVIDES_SAMPLES=" + ((oi.flags & 0x100) != 0) + ")");
        D<F_u4_p>(transform, 23)(transform, 0x10000000, IntPtr.Zero);
        D<F_u4_p>(transform, 23)(transform, 0x10000003, IntPtr.Zero);

        byte[] data = File.ReadAllBytes(a[0]);
        int pos = 0, frames = 0, chunk = 65536, no2d = 0;
        bool reported = false, drained = false;
        while (true)
        {
            // pull all output that is ready
            while (true)
            {
                OutBuf[] ob = new OutBuf[1];
                IntPtr mine = IntPtr.Zero;
                if ((oi.flags & 0x100) == 0)
                {
                    IntPtr buf;
                    if (mode == "sw-2d") MFCreate2DMediaBuffer(width, height, 0x3231564E, false, out buf);
                    else MFCreateMemoryBuffer(Math.Max(oi.size, width * height * 3 / 2), out buf);
                    MFCreateSample(out mine);
                    D<F_p>(mine, 42)(mine, buf); Marshal.Release(buf);
                    ob[0].sample = mine;
                }
                int st;
                hr = D<F_proc_out>(transform, 25)(transform, 0, 1, ob, out st);
                if (hr == unchecked((int)0xC00D6D61)) // STREAM_CHANGE
                {
                    W("stream change -> renegotiate");
                    if (!PickNv12()) return 1;
                    D<F_u4_outinfo>(transform, 7)(transform, 0, out oi);
                    W("output stream info: flags 0x" + oi.flags.ToString("x") + " size " + oi.size + " (PROVIDES_SAMPLES=" + ((oi.flags & 0x100) != 0) + ")");
                    if (mine != IntPtr.Zero) Marshal.Release(mine);
                    continue;
                }
                if (hr != 0)
                {
                    if (mine != IntPtr.Zero) Marshal.Release(mine);
                    if (hr != unchecked((int)0xC00D6D72)) W("ProcessOutput " + H(hr));
                    break;
                }
                frames++;
                IntPtr s = ob[0].sample, b;
                int nb; D<F_outu4>(s, 39)(s, out nb);
                D<F_u4_outp>(s, 40)(s, 0, out b);
                bool is2d = Has(b, IID_2D), is2d2 = Has(b, IID_2D2), isdxgi = Has(b, IID_DXGI);
                if (!is2d) no2d++;
                if (!reported)
                {
                    int max, cur; IntPtr p; int lhr = D<F_lock>(b, 3)(b, out p, out max, out cur);
                    if (lhr == 0) D<F_0>(b, 4)(b);
                    W("first frame: " + nb + " buffer(s); IMF2DBuffer " + is2d + ", IMF2DBuffer2 " + is2d2 +
                      ", IMFDXGIBuffer " + isdxgi + "; Lock " + H(lhr) + " length " + cur + " (sample from " +
                      (mine == IntPtr.Zero ? "decoder" : "caller") + ")");
                    reported = true;
                }
                Marshal.Release(b);
                if (ob[0].events != IntPtr.Zero) Marshal.Release(ob[0].events);
                Marshal.Release(s);
            }
            if (drained) break;
            if (pos >= data.Length)
            {
                D<F_u4_p>(transform, 23)(transform, 1 /*DRAIN*/, IntPtr.Zero);
                drained = true;
                continue;
            }
            int n = Math.Min(chunk, data.Length - pos);
            IntPtr ib; MFCreateMemoryBuffer(n, out ib);
            IntPtr ip; int imax, icur; D<F_lock>(ib, 3)(ib, out ip, out imax, out icur);
            Marshal.Copy(data, pos, ip, n); D<F_0>(ib, 4)(ib); D<F_u4>(ib, 6)(ib, n);
            IntPtr isam; MFCreateSample(out isam); D<F_p>(isam, 42)(isam, ib); Marshal.Release(ib);
            hr = D<F_u4_p_u4>(transform, 24)(transform, 0, isam, 0);
            Marshal.Release(isam);
            if (hr == unchecked((int)0xC00D36B5)) continue; // NOTACCEPTING: pull output first, resend
            if (hr != 0) { W("ProcessInput " + H(hr)); break; }
            pos += n;
        }
        W("decoded frames " + frames + ", frames without IMF2DBuffer " + no2d);
        return 0;
    }
}
