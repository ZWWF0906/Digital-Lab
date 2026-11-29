# DL-DEV-ICON-01: create the per-user development shortcut used by Explorer
# to resolve the branded taskbar icon for the npm-start runtime.
#
# The taskbar ignores BrowserWindow/PE icons when AppUserModelID is in use and
# no Start Menu shortcut can be resolved; it then falls back to the generic
# document icon. A shortcut whose icon lives outside the DSH-managed workspace
# is also required in this environment because Explorer's icon loader cannot
# reliably read assets under the workspace ACL.
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'node_modules\electron\dist\branded\electron.exe'
$sourceIcon = Join-Path $root 'build\icons\icon.ico'
$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$shortcutPath = Join-Path $startMenu 'DigitalLab.lnk'
$brandDir = Join-Path $env:APPDATA 'digital-lab\brand'
$brandIcon = Join-Path $brandDir 'DigitalLab.ico'

if (-not (Test-Path -LiteralPath $exe) -or -not (Test-Path -LiteralPath $sourceIcon)) {
  Write-Host 'Skipping development shortcut: branded runtime or icon missing.'
  exit 0
}

# Never overwrite an installed-app shortcut. Only update a shortcut that points
# at this project's branded Electron runtime (or is absent).
if (Test-Path -LiteralPath $shortcutPath) {
  try {
    $sh = New-Object -ComObject WScript.Shell
    $existing = $sh.CreateShortcut($shortcutPath)
    $target = [string]$existing.TargetPath
    if ($target -and $target -notmatch '(?i)\\node_modules\\electron\\dist\\branded\\electron\.exe$') {
      Write-Host 'Preserving existing non-development DigitalLab shortcut.'
      exit 0
    }
  } catch {
    Write-Host 'Skipping development shortcut: existing shortcut could not be inspected.'
    exit 0
  }
}

New-Item -ItemType Directory -Force -Path $brandDir | Out-Null
Copy-Item -LiteralPath $sourceIcon -Destination $brandIcon -Force

$csharp = @'
using System;
using System.Runtime.InteropServices;
using System.Text;

namespace DigitalLabDevShortcut {
  [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
  public class CShellLink { }

  [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  public interface IShellLinkW {
    void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszFile, int cch, IntPtr pfd, uint fFlags);
    void GetIDList(out IntPtr ppidl);
    void SetIDList(IntPtr pidl);
    void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszName, int cch);
    void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string pszName);
    void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszDir, int cch);
    void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string pszDir);
    void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszArgs, int cch);
    void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string pszArgs);
    void GetHotkey(out short pwHotkey);
    void SetHotkey(short wHotkey);
    void GetShowCmd(out int piShowCmd);
    void SetShowCmd(int iShowCmd);
    void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszIconPath, int cch, out int piIcon);
    void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string pszIconPath, int iIcon);
    void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string pszPathRel, uint dwReserved);
    void Resolve(IntPtr hwnd, uint fFlags);
    void SetPath([MarshalAs(UnmanagedType.LPWStr)] string pszFile);
  }

  [ComImport, Guid("0000010b-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  public interface IPersistFile {
    void GetClassID(out Guid pClassID);
    [PreserveSig] int IsDirty();
    void Load([MarshalAs(UnmanagedType.LPWStr)] string pszFileName, uint dwMode);
    void Save([MarshalAs(UnmanagedType.LPWStr)] string pszFileName, [MarshalAs(UnmanagedType.Bool)] bool fRemember);
    void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string pszFileName);
    void GetCurFile(out IntPtr ppszFileName);
  }

  [StructLayout(LayoutKind.Sequential, Pack = 4)]
  public struct PROPERTYKEY { public Guid fmtid; public uint pid; }

  [StructLayout(LayoutKind.Explicit)]
  public struct PROPVARIANT {
    [FieldOffset(0)] public ushort vt;
    [FieldOffset(8)] public IntPtr pointerValue;
  }

  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  public interface IPropertyStore {
    void GetCount(out uint cProps);
    void GetAt(uint iProp, out PROPERTYKEY pkey);
    void GetValue(ref PROPERTYKEY key, out PROPVARIANT pv);
    void SetValue(ref PROPERTYKEY key, ref PROPVARIANT pv);
    void Commit();
  }

  public static class Creator {
    private static readonly Guid AumidFmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");

    public static void Create(string path, string target, string args, string workdir, string icon, string aumid) {
      object obj = new CShellLink();
      var link = (IShellLinkW)obj;
      link.SetPath(target);
      link.SetArguments(args);
      link.SetWorkingDirectory(workdir);
      link.SetIconLocation(icon, 0);
      link.SetDescription("DigitalLab");
      var store = (IPropertyStore)obj;
      var key = new PROPERTYKEY { fmtid = AumidFmtid, pid = 5 };
      var pv = new PROPVARIANT { vt = 31, pointerValue = Marshal.StringToCoTaskMemUni(aumid) };
      try {
        store.SetValue(ref key, ref pv);
        store.Commit();
      } finally {
        Marshal.FreeCoTaskMem(pv.pointerValue);
      }
      ((IPersistFile)obj).Save(path, true);
    }
  }
}
'@

Add-Type -TypeDefinition $csharp
$argsValue = '"' + $root + '"'
[DigitalLabDevShortcut.Creator]::Create(
  $shortcutPath,
  $exe,
  $argsValue,
  $root,
  $brandIcon,
  'com.digitallab.desktop'
)

try { ie4uinit.exe -show } catch { }
Write-Host 'Prepared branded development shortcut.'
