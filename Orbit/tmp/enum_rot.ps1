$source = @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class RotInspector
{
    [DllImport("ole32.dll")]
    private static extern int GetRunningObjectTable(int reserved, out IRunningObjectTable prot);

    [DllImport("ole32.dll")]
    private static extern int CreateBindCtx(int reserved, out IBindCtx ppbc);

    public static Dictionary<string, object> Enumerate()
    {
        var result = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
        IRunningObjectTable rot;
        IBindCtx bindCtx;
        if (GetRunningObjectTable(0, out rot) != 0 || CreateBindCtx(0, out bindCtx) != 0)
            return result;

        IEnumMoniker enumMoniker;
        rot.EnumRunning(out enumMoniker);
        enumMoniker.Reset();
        var monikers = new IMoniker[1];
        IntPtr fetched = IntPtr.Zero;
        while (enumMoniker.Next(1, monikers, fetched) == 0)
        {
            string name;
            monikers[0].GetDisplayName(bindCtx, null, out name);
            object value;
            rot.GetObject(monikers[0], out value);
            result[name] = value;
        }
        return result;
    }
}
'@

Add-Type -TypeDefinition $source
$objects = [RotInspector]::Enumerate()
foreach ($entry in $objects.GetEnumerator() | Sort-Object Key) {
    $typeName = if ($null -eq $entry.Value) { '<null>' } else { $entry.Value.GetType().FullName }
    Write-Output ("{0}`t{1}" -f $entry.Key, $typeName)
}
