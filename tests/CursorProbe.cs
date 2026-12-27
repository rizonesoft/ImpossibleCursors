using System;
using System.IO;
using System.Text;
using System.Runtime.InteropServices;
public static class CursorProbe {
    [StructLayout(LayoutKind.Sequential)]
    struct Info { public int icon, x, y; public IntPtr mask, color; }
    [StructLayout(LayoutKind.Sequential)]
    struct Bitmap { public int type, width, height, stride; public short planes, bits; public IntPtr pixels; }
    [DllImport("user32", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern IntPtr LoadCursorFromFileW(string path);
    [DllImport("user32", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern IntPtr LoadImageW(IntPtr instance, string path, int type, int width, int height, int flags);
    [DllImport("user32")] static extern bool GetIconInfo(IntPtr handle, out Info info);
    [DllImport("user32")] static extern bool DestroyCursor(IntPtr handle);
    [DllImport("user32")] static extern bool DrawIconEx(IntPtr dc, int x, int y, IntPtr handle,
        int w, int h, int step, IntPtr brush, int flags);
    [DllImport("gdi32")] static extern int GetObjectW(IntPtr obj, int bytes, out Bitmap bitmap);
    [DllImport("gdi32")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32")] static extern IntPtr CreateBitmap(int w, int h, int planes, int bits, IntPtr data);
    [DllImport("gdi32")] static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
    [DllImport("gdi32")] static extern bool DeleteObject(IntPtr obj);
    [DllImport("gdi32")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32")] static extern int GetBitmapBits(IntPtr bmp, int length, byte[] pixels);

    [DllImport("setupapi", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern IntPtr SetupOpenInfFileW(string path, string cls, uint style, out uint line);
    [DllImport("setupapi", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern bool SetupGetSourceFileLocationW(IntPtr inf, IntPtr context, string name, out uint disk,
        System.Text.StringBuilder dir, int length, out uint needed);
    [DllImport("setupapi")] static extern void SetupCloseInfFile(IntPtr inf);
    [StructLayout(LayoutKind.Sequential)]
    struct Context { public IntPtr inf, current; public uint section, line; }
    [DllImport("setupapi", CharSet=CharSet.Unicode)]
    static extern bool SetupGetLineByIndexW(IntPtr inf, string section, uint index, out Context context);
    [DllImport("setupapi", CharSet=CharSet.Unicode)]
    static extern bool SetupGetStringFieldW(ref Context context, uint field, StringBuilder text, int length, out uint needed);
    [DllImport("setupapi", CharSet=CharSet.Unicode)]
    static extern bool SetupGetTargetPathW(IntPtr inf, IntPtr context, string section, StringBuilder path, int length, out uint needed);

    static string Field(IntPtr inf, string section, uint row, uint field) {
        Context context;
        uint needed;
        var value = new StringBuilder(4096);
        if (!SetupGetLineByIndexW(inf,section,row,out context) ||
            !SetupGetStringFieldW(ref context,field,value,value.Capacity,out needed))
            throw new Exception("Cannot resolve " + section);
        return value.ToString();
    }

    public static void CheckSources(string path, string[] names, string sandbox) {
        uint line, disk, needed;
        IntPtr inf = SetupOpenInfFileW(path,null,2,out line);
        if (inf == new IntPtr(-1)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        try {
            var target = new StringBuilder(1024);
            string expected = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),
                                           "Cursors", Path.GetFileName(sandbox));
            if (!SetupGetTargetPathW(inf,IntPtr.Zero,"CursorFiles",target,target.Capacity,out needed) ||
                !String.Equals(target.ToString(),expected,StringComparison.OrdinalIgnoreCase))
                throw new Exception("Incorrect cursor destination " + target);
            string[] slots = Field(inf,"CursorScheme",0,5).Split(',');
            if (slots.Length != 17) throw new Exception("Incorrect scheme length");
            for (uint i = 0; i < names.Length; ++i) {
                string name = Field(inf,"CursorFiles",i,1);
                if (name != names[i] || name != Path.GetFileName(name))
                    throw new Exception("Unexpected copy name");
                if (i < slots.Length && slots[i] != Path.Combine(target.ToString(), name))
                    throw new Exception("Incorrect scheme path " + slots[i]);
                var dir = new System.Text.StringBuilder(260);
                if (!SetupGetSourceFileLocationW(inf,IntPtr.Zero,name,out disk,dir,260,out needed) ||
                    disk != 1 || dir.Length != 0 ||
                    !System.IO.File.Exists(System.IO.Path.Combine(System.IO.Path.GetDirectoryName(path),name)))
                    throw new Exception("Missing INF source: " + name);
                // Redirect the resolved copy into the disposable test directory.
                File.Copy(Path.Combine(Path.GetDirectoryName(path),name), Path.Combine(sandbox,name));
            }
        } finally { SetupCloseInfFile(inf); }
    }

    static string Draw(IntPtr handle, int index, int size = 32) {
        IntPtr dc = CreateCompatibleDC(IntPtr.Zero);
        byte[] pixels = new byte[size*size*4];
        IntPtr bmp = CreateBitmap(size,size,1,32,IntPtr.Zero);
        IntPtr old = SelectObject(dc,bmp);
        try {
            if (old == IntPtr.Zero || !DrawIconEx(dc,0,0,handle,size,size,index,IntPtr.Zero,3))
                throw new Exception("DrawIconEx failed");
            SelectObject(dc,old);
            if (GetBitmapBits(bmp,pixels.Length,pixels) != pixels.Length) throw new Exception("readback failed");
            return Convert.ToBase64String(pixels);
        } finally { SelectObject(dc,old); DeleteObject(bmp); DeleteDC(dc); }
    }

    [DllImport("gdi32")] static extern int SetBitmapBits(IntPtr bmp, int length, byte[] pixels);

    // A screen to draw on: white, black, orange, and a pattern in which no two neighbours are the same.
    static byte[] Ground(int kind, int size) {
        byte[] all = new byte[size*size*4];
        for (int i = 0; i < size*size; i++) {
            int x = i % size, y = i / size;
            byte[] c = kind == 0 ? new byte[] {255,255,255} : kind == 1 ? new byte[] {0,0,0} : kind == 2 ? new byte[] {20,100,200}
                : new byte[] {(byte)(x*7+y*13), (byte)(x*29+y*3), (byte)(x*5+y*31)};
            Array.Copy(c,0,all,i*4,3);
        }
        return all;
    }

    // Picture STEP of a pointer of one bit on each of the four grounds, and its width and point.
    public static string[] Turned(string path, int size, int step) {
        IntPtr handle = LoadImageW(IntPtr.Zero,path,2,size,size,16);
        if (handle == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        try {
            var said = new string[5];
            Info info; Bitmap bitmap;
            if (!GetIconInfo(handle,out info) || info.color != IntPtr.Zero || GetObjectW(info.mask,Marshal.SizeOf(typeof(Bitmap)),out bitmap) == 0)
                throw new Exception("not a pointer of one bit");
            said[0] = bitmap.width + " " + bitmap.height + " " + info.x + " " + info.y;
            DeleteObject(info.mask);
            for (int kind = 0; kind < 4; kind++) {
                IntPtr dc = CreateCompatibleDC(IntPtr.Zero), bmp = CreateBitmap(size,size,1,32,IntPtr.Zero);
                byte[] pixels = Ground(kind,size);
                SetBitmapBits(bmp,pixels.Length,pixels);
                IntPtr old = SelectObject(dc,bmp);
                bool drawn = DrawIconEx(dc,0,0,handle,size,size,step,IntPtr.Zero,3);
                SelectObject(dc,old);
                int read = GetBitmapBits(bmp,pixels.Length,pixels);
                DeleteObject(bmp); DeleteDC(dc);
                if (!drawn || read != pixels.Length) throw new Exception("DrawIconEx failed");
                said[kind+1] = Convert.ToBase64String(pixels);
            }
            return said;
        } finally { DestroyCursor(handle); }
    }

    // Test-only USER32 query. Fail explicitly on hosts without frame metadata.
    [DllImport("user32", ExactSpelling=true)]
    static extern IntPtr GetCursorFrameInfo(IntPtr cursor, int reserved, int step, out int rate, out int count);

    public static string[] Frames(string path, int size = 32) {
        IntPtr handle = LoadImageW(IntPtr.Zero,path,2,size,size,16);
        if (handle == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        try {
            var frames = new string[24];
            for (int step = 0; step < frames.Length; step++) {
                int rate, count;
                IntPtr frame = GetCursorFrameInfo(handle,0,step,out rate,out count);
                if (frame == IntPtr.Zero || count != frames.Length)
                    throw new Exception("Incorrect frame count " + count);
                frames[step] = rate + " " + Shape(frame) + " " + Draw(handle,step,size);
            }
            return frames;
        } finally { DestroyCursor(handle); }
    }

    [DllImport("user32")] static extern int GetSystemMetricsForDpi(int index, uint dpi);

    // The width of a pointer that Windows asks for on a screen of this scale.
    public static int Asked(int percent) { return GetSystemMetricsForDpi(13,(uint)(96*percent/100)); }

    public static string Pixels(string path, int size) {
        string said = Check(path,false,size);
        IntPtr handle = LoadImageW(IntPtr.Zero,path,2,size,size,16);
        try { return said + " " + Draw(handle,0,size); } finally { DestroyCursor(handle); }
    }

    public static string Check(string path, bool animated, int size = 0) {
        IntPtr handle = size == 0 ? LoadCursorFromFileW(path) : LoadImageW(IntPtr.Zero,path,2,size,size,16);
        if (handle == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        try {
            if (animated && Draw(handle,0) == Draw(handle,1)) throw new Exception("animation did not advance");
            return Shape(handle);
        } finally { DestroyCursor(handle); }
    }

    // The width that was really loaded, whatever is drawn from it, and the point that clicks.
    static string Shape(IntPtr handle) {
        Info info = new Info();
        try {
            Bitmap bitmap;
            if (!GetIconInfo(handle,out info) || info.icon != 0 ||
                GetObjectW(info.color,Marshal.SizeOf(typeof(Bitmap)),out bitmap) == 0)
                throw new Exception("cursor information unavailable");
            return bitmap.width + " " + info.x + " " + info.y;
        } finally { DeleteObject(info.mask); DeleteObject(info.color); }
    }
}
