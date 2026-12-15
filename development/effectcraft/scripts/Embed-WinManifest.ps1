<#
.SYNOPSIS
    Embeds Windows Common Controls v6.0 + LongPathAware + PerMonitorV2 RT_MANIFEST (#1),
    and optionally a multi-size Windows .ico (RT_GROUP_ICON #1 + RT_ICON #1..N), into a
    PE executable using native Win32 UpdateResource APIs.
    Uses exact Win32 resource enumeration so it is 100% safe and idempotent on both MSVC
    (where winresource already embeds the 47 icon + VERSIONINFO) and MinGW GNU.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$ExePath,

    [string]$IconPath,
    [string]$AppName = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $ExePath)) {
    throw "Executable not found: $ExePath"
}
if ($IconPath -and -not (Test-Path -LiteralPath $IconPath)) {
    throw "Icon file not found: $IconPath"
}

$manifestXml = @"
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0" xmlns:asmv3="urn:schemas-microsoft-com:asm.v3">
  <asmv3:application>
    <asmv3:windowsSettings xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">
      <longPathAware>true</longPathAware>
      <dpiAwareness>PerMonitorV2</dpiAwareness>
    </asmv3:windowsSettings>
  </asmv3:application>
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v2">
    <security>
      <requestedPrivileges>
        <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
      </requestedPrivileges>
    </security>
  </trustInfo>
  <dependency>
    <dependentAssembly>
      <assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/>
    </dependentAssembly>
  </dependency>
</assembly>
"@

if (-not ([System.Management.Automation.PSTypeName]'SoundCraftWinResPatcherV3').Type) {
    $cs = @"
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Runtime.InteropServices;

public static class SoundCraftWinResPatcherV3 {
    const int  RT_ICON                  = 3;
    const int  RT_GROUP_ICON            = 14;
    const int  RT_MANIFEST              = 24;
    const uint LOAD_LIBRARY_AS_DATAFILE = 0x00000002;

    delegate bool EnumNameProc(IntPtr hMod, IntPtr lpType, IntPtr lpName, IntPtr lParam);
    delegate bool EnumLangProc(IntPtr hMod, IntPtr lpType, IntPtr lpName, ushort wLang, IntPtr lParam);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr LoadLibraryEx(string lpFileName, IntPtr hFile, uint dwFlags);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool FreeLibrary(IntPtr hModule);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool EnumResourceNames(IntPtr hModule, IntPtr lpType, EnumNameProc lpEnumFunc, IntPtr lParam);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool EnumResourceLanguages(IntPtr hModule, IntPtr lpType, IntPtr lpName, EnumLangProc lpEnumFunc, IntPtr lParam);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr BeginUpdateResource(string pFileName, bool bDeleteExistingResources);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool UpdateResource(IntPtr hUpdate, IntPtr lpType, IntPtr lpName, ushort wLanguage, byte[] lpData, uint cbData);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool EndUpdateResource(IntPtr hUpdate, bool fDiscard);

    static void InspectExisting(string exePath, out List<ushort> manifestLangs, out bool hasAnyGroupIcon) {
        manifestLangs = new List<ushort>();
        hasAnyGroupIcon = false;
        IntPtr mod = LoadLibraryEx(exePath, IntPtr.Zero, LOAD_LIBRARY_AS_DATAFILE);
        if (mod == IntPtr.Zero) return;
        try {
            List<ushort> langs = manifestLangs;
            EnumResourceLanguages(mod, (IntPtr)RT_MANIFEST, (IntPtr)1, (hm, t, n, lang, lp) => {
                langs.Add(lang);
                return true;
            }, IntPtr.Zero);

            bool foundIcon = false;
            EnumResourceNames(mod, (IntPtr)RT_GROUP_ICON, (hm, t, n, lp) => {
                foundIcon = true;
                return false;
            }, IntPtr.Zero);
            hasAnyGroupIcon = foundIcon;
        } finally {
            FreeLibrary(mod);
        }
    }

    public static bool Embed(string exePath, string xml, string icoPath) {
        List<ushort> manifestLangs;
        bool hasAnyGroupIcon;
        InspectExisting(exePath, out manifestLangs, out hasAnyGroupIcon);

        byte[] manifestData = new UTF8Encoding(false).GetBytes(xml);
        IntPtr h = BeginUpdateResource(exePath, false);
        if (h == IntPtr.Zero) {
            throw new InvalidOperationException("BeginUpdateResource failed: " + Marshal.GetLastWin32Error());
        }
        bool embeddedIcon = false;
        try {
            // Remove only actually-present non-neutral manifest languages (avoids duplicate manifests & error 1359)
            foreach (ushort lang in manifestLangs) {
                if (lang != 0) {
                    UpdateResource(h, (IntPtr)RT_MANIFEST, (IntPtr)1, lang, null, 0);
                }
            }
            if (!UpdateResource(h, (IntPtr)RT_MANIFEST, (IntPtr)1, 0, manifestData, (uint)manifestData.Length)) {
                throw new InvalidOperationException("UpdateResource(RT_MANIFEST) failed: " + Marshal.GetLastWin32Error());
            }

            // Embed icon only when requested and not already embedded (e.g. by MSVC winresource)
            if (!string.IsNullOrEmpty(icoPath) && !hasAnyGroupIcon) {
                byte[] ico = File.ReadAllBytes(icoPath);
                if (ico.Length < 6) throw new InvalidOperationException("ICO file too small");
                ushort reserved = BitConverter.ToUInt16(ico, 0);
                ushort type     = BitConverter.ToUInt16(ico, 2);
                ushort count    = BitConverter.ToUInt16(ico, 4);
                if (reserved != 0 || type != 1 || count == 0) {
                    throw new InvalidOperationException("Invalid ICO header");
                }
                if (ico.Length < 6 + count * 16) {
                    throw new InvalidOperationException("Truncated ICO directory");
                }

                byte[] grp = new byte[6 + count * 14];
                Buffer.BlockCopy(ico, 0, grp, 0, 6);

                for (ushort i = 0; i < count; i++) {
                    int srcEntry = 6 + i * 16;
                    int dstEntry = 6 + i * 14;
                    uint bytesInRes = BitConverter.ToUInt32(ico, srcEntry + 8);
                    uint imgOffset  = BitConverter.ToUInt32(ico, srcEntry + 12);
                    if (imgOffset + bytesInRes > (uint)ico.Length) {
                        throw new InvalidOperationException("ICO image entry out of bounds");
                    }

                    Buffer.BlockCopy(ico, srcEntry, grp, dstEntry, 12);
                    ushort resId = (ushort)(i + 1);
                    byte[] idBytes = BitConverter.GetBytes(resId);
                    grp[dstEntry + 12] = idBytes[0];
                    grp[dstEntry + 13] = idBytes[1];

                    byte[] img = new byte[bytesInRes];
                    Buffer.BlockCopy(ico, (int)imgOffset, img, 0, (int)bytesInRes);
                    if (!UpdateResource(h, (IntPtr)RT_ICON, (IntPtr)resId, 0, img, bytesInRes)) {
                        throw new InvalidOperationException("UpdateResource(RT_ICON #" + resId + ") failed: " + Marshal.GetLastWin32Error());
                    }
                }

                if (!UpdateResource(h, (IntPtr)RT_GROUP_ICON, (IntPtr)1, 0, grp, (uint)grp.Length)) {
                    throw new InvalidOperationException("UpdateResource(RT_GROUP_ICON) failed: " + Marshal.GetLastWin32Error());
                }
                embeddedIcon = true;
            }
        } catch {
            EndUpdateResource(h, true);
            throw;
        }
        if (!EndUpdateResource(h, false)) {
            throw new InvalidOperationException("EndUpdateResource failed: " + Marshal.GetLastWin32Error());
        }
        return embeddedIcon;
    }
}
"@
    Add-Type -TypeDefinition $cs
}

$maxAttempts = 6
$didIcon = $false
for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
    try {
        $didIcon = [SoundCraftWinResPatcherV3]::Embed($ExePath, $manifestXml, $IconPath)
        break
    } catch {
        if ($attempt -eq $maxAttempts) { throw }
        Start-Sleep -Milliseconds (350 * $attempt)
    }
}
if ($didIcon) {
    Write-Host "[WINRES] Embedded Common-Controls v6 + PerMonitorV2 manifest & SoundCraft 47 icon into $(Split-Path -Leaf $ExePath)" -ForegroundColor DarkGray
} elseif ($IconPath) {
    Write-Host "[WINRES] Embedded Common-Controls v6 + PerMonitorV2 manifest into $(Split-Path -Leaf $ExePath) (existing PE icon preserved)" -ForegroundColor DarkGray
} else {
    Write-Host "[MANIFEST] Embedded Common-Controls v6 + PerMonitorV2 manifest into $(Split-Path -Leaf $ExePath)" -ForegroundColor DarkGray
}
