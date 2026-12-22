#requires -Version 7.0
<#
ADeona — emulator end-to-end smoke test (QA evidence collector).

What it does:
  1. Finds an online emulator (or boots the given AVD headless).
  2. Waits for sys.boot_completed.
  3. Installs the debug APK, grants notification-listener access, launches MainActivity.
  4. Screenshots + uiautomator dumps the UI (key tabs: 首页/记录/实验室/设置).
  5. Posts normal/ad notifications via `adb shell cmd notification post -S bigtext`.
  6. Polls `dumpsys notification --noredact` to see whether each notification survived or was revoked.
  7. Pulls the app SQLite DB (run-as) + logcat, inspects history rows/log reasons.
  8. Records Shizuku-unavailable degradation evidence.
Never reports PASS when evidence is missing: unavailable steps become FAIL or UNVERIFIED.

Usage:
  pwsh -File scripts/qa/smoke_emulator.ps1
  pwsh -File scripts/qa/smoke_emulator.ps1 -Avd mrr2 -Apk app/build/outputs/apk/debug/app-debug.apk
#>
[CmdletBinding()]
param(
    [string]$Avd = 'mrr2',
    [string]$Apk = '',
    [string]$Serial = '',
    [string]$OutDir = '',
    [string]$Adb = 'C:\Android\Sdk\platform-tools\adb.exe',
    [string]$Emulator = 'C:\Android\Sdk\emulator\emulator.exe',
    [string]$PythonExe = 'python',
    [int]$BootTimeoutSec = 360,
    [int]$ResultTimeoutSec = 20,
    [switch]$NoStart,
    [switch]$KeepRunning
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$script:Root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
if (-not $Apk) { $Apk = Join-Path $script:Root 'app\build\outputs\apk\debug\app-debug.apk' }
if (-not $OutDir) { $OutDir = Join-Path $script:Root 'scripts\qa\artifacts\emulator' }
$script:ApkPath = [IO.Path]::GetFullPath($Apk)
$script:OutDir = [IO.Path]::GetFullPath($OutDir)
$script:AdbPath = $Adb
$script:EmulatorPath = $Emulator
$script:Serial = $Serial
$script:Package = 'com.adeona.app'
$script:ListenerComponent = 'com.adeona.app/com.adeona.app.service.AdGuardListenerService'
$script:Checks = [System.Collections.Generic.List[object]]::new()
$script:StartedEmulator = $false
$script:EmulatorProc = $null
$script:TestResults = [System.Collections.Generic.List[object]]::new()
$script:UiSnapshots = [System.Collections.Generic.List[object]]::new()
$script:Artifacts = [System.Collections.Generic.List[object]]::new()
$script:StartedAt = Get-Date

New-Item -ItemType Directory -Force -Path $script:OutDir | Out-Null
$script:ResultPath = Join-Path $script:OutDir 'result.json'

function Write-Log([string]$Message) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $Message
    Write-Host $line
}

function Add-Check {
    param([string]$Name, [string]$Status, [string]$Detail)
    $script:Checks.Add([pscustomobject]@{ name = $Name; status = $Status; detail = $Detail })
    Write-Host ("[{0}] {1} — {2}" -f $Status, $Name, $Detail)
}

function Add-Artifact([string]$Path, [string]$Desc) {
    if (Test-Path -LiteralPath $Path) {
        $item = Get-Item -LiteralPath $Path
        $script:Artifacts.Add([pscustomobject]@{
            path    = [IO.Path]::GetRelativePath($script:Root, $item.FullName).Replace('\', '/')
            bytes   = $item.Length
            desc    = $Desc
        })
    }
}

function Invoke-Adb {
    param([string[]]$AdbArgs, [int]$TimeoutMs = 60000)
    $all = @()
    if ($script:Serial) { $all += @('-s', $script:Serial) }
    $all += $AdbArgs
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $script:AdbPath @all 2>&1 | Out-String
        $code = $LASTEXITCODE
        return [pscustomobject]@{ ExitCode = $code; Output = $out.TrimEnd(); Ok = ($code -eq 0) }
    } catch {
        return [pscustomobject]@{ ExitCode = -1; Output = $_.Exception.Message; Ok = $false }
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Invoke-Shell {
    param([string]$Command)
    return Invoke-Adb -AdbArgs @('shell', $Command)
}

function Get-OnlineDevices {
    $r = Invoke-Adb -AdbArgs @('devices')
    if (-not $r.Ok) { return @() }
    $list = @()
    foreach ($line in ($r.Output -split "`r?`n")) {
        if ($line -match '^(\S+)\s+device$') { $list += $Matches[1] }
    }
    return $list
}

function Copy-RunAsFile {
    param([string]$RemotePath, [string]$LocalPath)
    try {
        $psi = [System.Diagnostics.ProcessStartInfo]::new($script:AdbPath)
        if ($script:Serial) { $psi.ArgumentList.Add('-s'); $psi.ArgumentList.Add($script:Serial) }
        foreach ($a in @('exec-out', 'run-as', $script:Package, 'cat', $RemotePath)) { $psi.ArgumentList.Add($a) }
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.UseShellExecute = $false
        $p = [System.Diagnostics.Process]::Start($psi)
        $errTask = $p.StandardError.ReadToEndAsync()
        $parent = Split-Path -Parent $LocalPath
        if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        $fs = [IO.File]::Open($LocalPath, [IO.FileMode]::Create, [IO.FileAccess]::Write)
        try { $p.StandardOutput.BaseStream.CopyTo($fs) } finally { $fs.Dispose() }
        $p.WaitForExit()
        $err = $errTask.GetAwaiter().GetResult()
        $len = if (Test-Path -LiteralPath $LocalPath) { (Get-Item -LiteralPath $LocalPath).Length } else { 0 }
        return [pscustomobject]@{ Ok = ($p.ExitCode -eq 0 -and $len -gt 0); ExitCode = $p.ExitCode; Bytes = $len; Error = $err.Trim() }
    } catch {
        return [pscustomobject]@{ Ok = $false; ExitCode = -1; Bytes = 0; Error = $_.Exception.Message }
    }
}

function Save-Screenshot {
    param([string]$Name)
    $remote = "/sdcard/${Name}.png"
    $local = Join-Path $script:OutDir $Name
    $r1 = Invoke-Adb -AdbArgs @('shell', 'screencap', '-p', $remote)
    if (-not $r1.Ok) { Write-Log "screencap failed: $($r1.Output)"; return $false }
    $r2 = Invoke-Adb -AdbArgs @('pull', $remote, $local)
    Invoke-Adb -AdbArgs @('shell', 'rm', '-f', $remote) | Out-Null
    if ($r2.Ok -and (Test-Path -LiteralPath $local) -and (Get-Item -LiteralPath $local).Length -gt 2000) {
        Add-Artifact $local "screenshot $Name"
        return $true
    }
    Write-Log "screenshot pull failed: $($r2.Output)"
    return $false
}

function Get-UiDump {
    param([string]$Name)
    $remote = '/sdcard/qa_ui.xml'
    $local = Join-Path $script:OutDir $Name
    $r1 = Invoke-Shell "uiautomator dump --compressed $remote"
    if ($r1.Output -notmatch 'UI hierchary dumped|dumped to') {
        Write-Log "uiautomator dump not confirmed: $($r1.Output)"
    }
    $r2 = Invoke-Adb -AdbArgs @('pull', $remote, $local)
    Invoke-Adb -AdbArgs @('shell', 'rm', '-f', $remote) | Out-Null
    if (-not ($r2.Ok -and (Test-Path -LiteralPath $local))) { return $null }
    try {
        [xml]$doc = Get-Content -LiteralPath $local -Raw -Encoding UTF8
        return $doc
    } catch {
        Write-Log "XML parse failed for $local : $($_.Exception.Message)"
        return $null
    }
}

function Get-UiTexts {
    param($Doc)
    $texts = [System.Collections.Generic.List[string]]::new()
    if ($null -eq $Doc) { return $texts }
    foreach ($n in $Doc.SelectNodes('//node')) {
        foreach ($attr in @('text', 'content-desc')) {
            $v = $n.GetAttribute($attr)
            if ($v -and $v.Trim()) {
                if (-not $texts.Contains($v.Trim())) { $texts.Add($v.Trim()) }
            }
        }
    }
    return $texts
}

function Get-Bounds {
    param($Doc, [string]$Pattern)
    if ($null -eq $Doc) { return $null }
    foreach ($n in $Doc.SelectNodes('//node')) {
        $t = ("{0} {1}" -f $n.GetAttribute('text'), $n.GetAttribute('content-desc')).Trim()
        if ($t -and $t -match $Pattern) {
            $b = $n.GetAttribute('bounds')
            if ($b -match '^\[(\d+),(\d+)\]\[(\d+),(\d+)\]$') {
                return [pscustomobject]@{
                    left = [int]$Matches[1]; top = [int]$Matches[2]
                    right = [int]$Matches[3]; bottom = [int]$Matches[4]
                    text = $t
                }
            }
        }
    }
    return $null
}

function Tap-Text {
    param([string]$Pattern)
    $doc = Get-UiDump 'ui_tap_tmp.xml'
    $b = Get-Bounds $doc $Pattern
    if ($null -eq $b) { Write-Log "Tap-Text: no node matching '$Pattern'"; return $false }
    $x = [int](($b.left + $b.right) / 2)
    $y = [int](($b.top + $b.bottom) / 2)
    $r = Invoke-Shell "input tap $x $y"
    Write-Log "Tap '$($b.text)' @ ($x,$y) -> exit $($r.ExitCode)"
    Start-Sleep -Milliseconds 1500
    return $r.Ok
}

function Capture-UiState {
    param([string]$Name, [string]$ScreenshotName)
    $doc = Get-UiDump "ui_$Name.xml"
    $texts = @(Get-UiTexts $doc)
    $shot = Save-Screenshot $ScreenshotName
    $state = [pscustomobject]@{
        name = $Name
        screenshot = if ($shot) { "scripts/qa/artifacts/emulator/$ScreenshotName" } else { $null }
        node_count = if ($null -ne $doc) { $doc.SelectNodes('//node').Count } else { 0 }
        texts = $texts
    }
    $script:UiSnapshots.Add($state)
    Add-Artifact (Join-Path $script:OutDir "ui_$Name.xml") "uiautomator dump $Name"
    return $state
}

function Save-Logcat([string]$Name) {
    $local = Join-Path $script:OutDir $Name
    $r = Invoke-Adb -AdbArgs @('logcat', '-d', '-v', 'threadtime')
    if ($r.Ok) {
        Set-Content -LiteralPath $local -Value $r.Output -Encoding UTF8
        Add-Artifact $local "logcat dump $Name"
    }
    return $local
}

function Get-EmulatorLogTail([int]$Lines = 25) {
    $f = Join-Path $script:OutDir 'emulator_stderr.log'
    if (Test-Path -LiteralPath $f) { return (Get-Content -LiteralPath $f -Tail $Lines -ErrorAction SilentlyContinue) -join "`n" }
    return ''
}

try {
    Write-Log "root: $($script:Root)"
    Write-Log "APK : $($script:ApkPath)"
    Write-Log "out : $($script:OutDir)"

    # ---------- preconditions ----------
    if (-not (Test-Path -LiteralPath $script:AdbPath)) { throw "adb not found at $($script:AdbPath)" }
    if (-not (Test-Path -LiteralPath $script:ApkPath)) {
        Add-Check 'apk_present' 'FAIL' "APK not found: $($script:ApkPath)"
        throw "APK not built yet: $($script:ApkPath)"
    }
    $apkHash = (Get-FileHash -LiteralPath $script:ApkPath -Algorithm SHA256).Hash.ToLower()
    Add-Check 'apk_present' 'PASS' "size=$((Get-Item -LiteralPath $script:ApkPath).Length) sha256=$apkHash"

    # ---------- device discovery ----------
    $devices = @(Get-OnlineDevices)
    Write-Log "online devices: $($devices -join ', ')"
    if ($script:Serial) {
        if ($devices -notcontains $script:Serial) { throw "requested device '$($script:Serial)' is not online (online: $($devices -join ', '))" }
    } elseif ($devices.Count -gt 0) {
        $preferred = @($devices | Where-Object { $_ -like 'emulator-*' })
        $script:Serial = if ($preferred.Count -gt 0) { $preferred[0] } else { $devices[0] }
        Write-Log "using existing device: $($script:Serial)"
    } else {
        if ($NoStart) { throw 'no online device and -NoStart was specified' }
        if (-not (Test-Path -LiteralPath $script:EmulatorPath)) { throw "emulator binary not found at $($script:EmulatorPath)" }
        $emuOut = Join-Path $script:OutDir 'emulator_stdout.log'
        $emuErr = Join-Path $script:OutDir 'emulator_stderr.log'
        $emuArgs = @('-avd', $Avd, '-no-window', '-no-snapshot', '-gpu', 'swiftshader_indirect', '-no-audio', '-no-boot-anim')
        Write-Log "starting emulator: $($script:EmulatorPath) $($emuArgs -join ' ')"
        $script:EmulatorProc = Start-Process -FilePath $script:EmulatorPath -ArgumentList $emuArgs `
            -RedirectStandardOutput $emuOut -RedirectStandardError $emuErr -PassThru -WindowStyle Hidden
        $script:StartedEmulator = $true
        $deadline = (Get-Date).AddSeconds($BootTimeoutSec)
        $found = $null
        while ((Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 3
            if ($script:EmulatorProc.HasExited) {
                throw "emulator process exited early (code $($script:EmulatorProc.ExitCode)). stderr tail: $(Get-EmulatorLogTail)"
            }
            $devices = @(Get-OnlineDevices)
            $emus = @($devices | Where-Object { $_ -like 'emulator-*' })
            if ($emus.Count -gt 0) { $found = $emus[0]; break }
        }
        if (-not $found) { throw "emulator did not register with adb within ${BootTimeoutSec}s. stderr tail: $(Get-EmulatorLogTail)" }
        $script:Serial = $found
        Add-Check 'emulator_started' 'PASS' "avd=$Avd serial=$($script:Serial)"
        Write-Log "emulator online: $($script:Serial)"
    }

    Add-Check 'device_selected' 'PASS' "serial=$($script:Serial)"
    $adbVer = (Invoke-Adb -AdbArgs @('version')).Output -split "`n" | Select-Object -First 1
    Write-Log "adb: $adbVer"

    # ---------- wait boot ----------
    $bootDeadline = (Get-Date).AddSeconds($BootTimeoutSec)
    $booted = $false
    while ((Get-Date) -lt $bootDeadline) {
        $p = Invoke-Shell 'getprop sys.boot_completed'
        if ($p.Output.Trim() -eq '1') { $booted = $true; break }
        if ($script:StartedEmulator -and $script:EmulatorProc.HasExited) {
            break
        }
        Start-Sleep -Seconds 3
    }
    if (-not $booted) {
        Save-Logcat 'logcat_boot_failed.txt' | Out-Null
        throw "sys.boot_completed != 1 within ${BootTimeoutSec}s (serial=$($script:Serial)). emulator stderr tail: $(Get-EmulatorLogTail)"
    }
    Add-Check 'boot_completed' 'PASS' "serial=$($script:Serial) prop=$((Invoke-Shell 'getprop ro.build.version.release').Output.Trim()) sdk=$((Invoke-Shell 'getprop ro.build.version.sdk').Output.Trim())"

    # unlock / keep screen on
    Invoke-Shell 'input keyevent KEYCODE_WAKEUP' | Out-Null
    Invoke-Shell 'wm dismiss-keyguard' | Out-Null
    Invoke-Shell 'settings put global stay_on_while_plugged_in 7' | Out-Null
    Start-Sleep -Seconds 2

    # ---------- install ----------
    $inst = Invoke-Adb -AdbArgs @('install', '-r', '-t', $script:ApkPath)
    if ($inst.Output -notmatch '(?m)^Success\s*$' -and $inst.Output -notmatch 'Success') {
        Add-Check 'apk_install' 'FAIL' $inst.Output
        throw "adb install failed: $($inst.Output)"
    }
    Add-Check 'apk_install' 'PASS' ($inst.Output -replace "`r?`n", ' | ')
    $pkgPath = (Invoke-Shell "pm path $($script:Package)").Output -replace "`r?`n", '; '
    Add-Check 'package_installed' ($(if ($pkgPath -match 'package:') { 'PASS' } else { 'FAIL' })) $pkgPath
    # Deterministic baseline: clear previous app data (history/settings) before granting + testing.
    $clear = Invoke-Shell "pm clear $($script:Package)"
    Add-Check 'app_data_cleared' ($(if ($clear.Output -match 'Success') { 'PASS' } else { 'WARN' })) $clear.Output
    Start-Sleep -Seconds 1

    # v5 guard feature: grant POST_NOTIFICATIONS up front so the first-launch
    # permission dialog does not block UI automation (API 33+).
    $grantPost = Invoke-Shell "pm grant $($script:Package) android.permission.POST_NOTIFICATIONS"
    Write-Log "pm grant POST_NOTIFICATIONS: exit=$($grantPost.ExitCode) out=$($grantPost.Output)"
    if ($grantPost.ExitCode -ne 0) {
        Add-Check 'post_notifications_granted' 'WARN' $grantPost.Output.Trim()
    } else {
        Add-Check 'post_notifications_granted' 'PASS' 'granted via pm grant before launch'
    }

    # ---------- notification listener grant ----------
    $grant = Invoke-Shell "cmd notification allow_listener $($script:ListenerComponent)"
    Write-Log "allow_listener: exit=$($grant.ExitCode) out=$($grant.Output)"
    Start-Sleep -Seconds 1
    $enabled = (Invoke-Shell 'settings get secure enabled_notification_listeners').Output.Trim()
    $hasEnabled = $enabled -match [regex]::Escape($script:Package)
    Add-Check 'listener_granted_settings' ($(if ($hasEnabled) { 'PASS' } else { 'FAIL' })) $enabled
    $appops = Invoke-Shell "appops set $($script:Package) RECEIVE_SENSITIVE_NOTIFICATIONS allow"
    Write-Log "appops RECEIVE_SENSITIVE_NOTIFICATIONS: exit=$($appops.ExitCode) out=$($appops.Output)"
    $appopsGet = Invoke-Shell "appops get $($script:Package) RECEIVE_SENSITIVE_NOTIFICATIONS"
    Add-Check 'appops_sensitive_notifications' ($(if ($appopsGet.Output -match 'allow') { 'PASS' } else { 'WARN' })) $appopsGet.Output.Trim()

    # ---------- clear logcat, launch app ----------
    Invoke-Adb -AdbArgs @('logcat', '-c') | Out-Null
    $launch = Invoke-Shell "am start -W -n $($script:Package)/.MainActivity"
    Write-Log "launch: $($launch.Output -replace "`r?`n", ' | ')"
    Add-Check 'main_activity_launch' ($(if ($launch.Output -match 'Status: ok' -or $launch.Output -match 'Activity: com.adeona.app/.MainActivity') { 'PASS' } else { 'FAIL' })) ($launch.Output -replace "`r?`n", ' | ')
    Start-Sleep -Seconds 6

    $focus = (Invoke-Shell 'dumpsys activity activities').Output
    $resumed = ($focus -split "`r?`n" | Where-Object { $_ -match 'mResumedActivity|topResumedActivity' } | Select-Object -First 2) -join ' | '
    Add-Check 'main_activity_foreground' ($(if ($resumed -match 'com\.adeona\.app') { 'PASS' } else { 'FAIL' })) $resumed

    # ---------- home UI ----------
    $homeUi = Capture-UiState -Name 'home' -ScreenshotName '01_home.png'
    $homeTexts = @($homeUi.texts)
    $homeAll = $homeTexts -join " || "
    $tabs = @('首页', '记录', '实验室', '设置')
    $missingTabs = @($tabs | Where-Object { $homeAll -notmatch [regex]::Escape($_) })
    if ($homeUi.node_count -eq 0) {
        Add-Check 'ui_home_key_texts' 'UNVERIFIED' 'uiautomator dump returned 0 nodes'
    } else {
        Add-Check 'ui_home_key_texts' ($(if ($missingTabs.Count -eq 0) { 'PASS' } else { 'FAIL' })) ("nodes=$($homeUi.node_count); missing=" + ($missingTabs -join ',') + "; texts=" + ($homeTexts -join ' | '))
    }

    # listener live-service evidence
    $notifDump = Invoke-Shell 'dumpsys notification --noredact'
    $liveListener = ($notifDump.Output -split "`r?`n" | Where-Object { $_ -match 'AdGuardListenerService' } | Select-Object -First 5) -join ' | '
    Add-Check 'listener_live_service' ($(if ($liveListener) { 'PASS' } else { 'FAIL' })) $(if ($liveListener) { $liveListener } else { 'AdGuardListenerService not present in dumpsys notification' })

    # ---------- notification tests ----------
    $stamp = Get-Date -Format 'HHmmss'
    $tests = @(
        @{ name = 'normal_lunch'; title = '午休提醒'; body = '下午三点一起去楼下吃午饭吗？'; expect = 'allowed' },
        @{ name = 'normal_otp'; title = '验证码'; body = '您的登录验证码是 482913，10分钟内有效，请勿泄露。'; expect = 'allowed' },
        @{ name = 'ad_promo'; title = '限时特惠'; body = '【幸福购】双十二狂欢盛典全场五折起，点击 https://sale.example.com 立即抢购，回T退订'; expect = 'blocked' },
        @{ name = 'ad_coupon'; title = '恭喜中奖'; body = '恭喜您获得100元无门槛优惠券，今日领取立减，回复1立即参与活动！'; expect = 'blocked' },
        # Added for v4 regression (lead request): a normal friend congratulating on a prize must not be blocked.
        # The four original notifications above stay byte-for-byte unchanged for before/after comparison.
        @{ name = 'normal_friend_congrats'; title = '周末聚餐'; body = '听说你中奖了，恭喜！周末有空一起吃饭吗？'; expect = 'allowed' }
    )
    foreach ($t in $tests) {
        $tag = "qa_$($t.name)_$stamp"
        $body = $t.body
        $title = $t.title
        $postCmd = "cmd notification post -S bigtext -t '$title' $tag '$body'"
        $r = Invoke-Shell $postCmd
        Start-Sleep -Milliseconds 1200
        $dump0 = (Invoke-Shell 'dumpsys notification --noredact').Output
        # Only an active NotificationRecord counts as "still present". The history lines
        # ("intercepted: 0|pkg|id|tag|uid,new:...") keep the tag forever and must not be
        # mistaken for a surviving notification.
        $appeared = [bool]($dump0 -match ('NotificationRecord\([^\r\n]*tag=' + [regex]::Escape($tag) + '(?:\s|$)'))
        $finalPresent = $appeared
        $elapsedMs = 1200
        if ($t.expect -eq 'blocked' -and $appeared) {
            $deadline = (Get-Date).AddSeconds($ResultTimeoutSec)
            while ((Get-Date) -lt $deadline) {
                Start-Sleep -Milliseconds 700
                $elapsedMs += 700
                $d = (Invoke-Shell 'dumpsys notification --noredact').Output
                $finalPresent = [bool]($d -match ('NotificationRecord\([^\r\n]*tag=' + [regex]::Escape($tag) + '(?:\s|$)'))
                if (-not $finalPresent) { break }
            }
        } elseif ($appeared) {
            Start-Sleep -Seconds 3
            $elapsedMs += 3000
            $d = (Invoke-Shell 'dumpsys notification --noredact').Output
            $finalPresent = [bool]($d -match ('NotificationRecord\([^\r\n]*tag=' + [regex]::Escape($tag) + '(?:\s|$)'))
        }
        $status = 'UNVERIFIED'
        $detail = ''
        if (-not $r.Ok) {
            $status = 'FAIL'; $detail = "cmd notification post failed: $($r.Output)"
        } elseif (-not $appeared) {
            $status = 'UNVERIFIED'; $detail = "tag '$tag' never appeared in dumpsys notification (shell notify may be filtered); cmd out: $($r.Output)"
        } else {
            $observed = if ($finalPresent) { 'allowed(present)' } else { 'blocked(revoked)' }
            $want = if ($t.expect -eq 'blocked') { 'blocked(revoked)' } else { 'allowed(present)' }
            $status = if ($observed -eq $want) { 'PASS' } else { 'FAIL' }
            $detail = "expected=$want observed=$observed elapsedMs=$elapsedMs tag=$tag"
        }
        Add-Check "notify_$($t.name)" $status $detail
        $script:TestResults.Add([pscustomobject]@{
            name = $t.name; title = $title; body = $body; tag = $tag
            expect = $t.expect; cmd_exit = $r.ExitCode; cmd_output = $r.Output
            appeared_in_dumpsys = $appeared; still_present_after_wait = $finalPresent
            elapsed_ms = $elapsedMs; status = $status; detail = $detail
        })
        Write-Log "notify $($t.name): $status — $detail"
        # leave the allowed ones around briefly; do not clean up ad tags if they survived (that is evidence)
    }

    # ---------- tab screenshots ----------
    if ($homeUi.node_count -gt 0) {
        foreach ($tab in @('实验室', '记录', '设置', '首页')) {
            $tapped = Tap-Text -Pattern ("^{0}$" -f [regex]::Escape($tab))
            if ($tapped) {
                $slug = switch ($tab) { '实验室' { 'lab' } '记录' { 'history' } '设置' { 'settings' } '首页' { 'home2' } }
                $st = Capture-UiState -Name $slug -ScreenshotName ("02_{0}.png" -f $slug)
                Write-Log "tab $tab captured: nodes=$($st.node_count)"
            } else {
                Add-Check "ui_tab_$tab" 'UNVERIFIED' 'could not locate tab node in uiautomator dump'
            }
        }
    }

    # ---------- logcat & DB evidence ----------
    $logPath = Save-Logcat 'logcat.txt'
    $logText = if (Test-Path -LiteralPath $logPath) { Get-Content -LiteralPath $logPath -Raw -Encoding UTF8 } else { '' }
    $appLogLines = @()
    if ($logText) {
        $appLogLines = @(($logText -split "`r?`n") | Where-Object {
                $_ -match 'com\.adeona\.app|AdGuardListener|Adeona|OnnxAdClassifier|adeona'
            })
    }
    $filteredPath = Join-Path $script:OutDir 'logcat_app.txt'
    Set-Content -LiteralPath $filteredPath -Value ($appLogLines -join "`n") -Encoding UTF8
    Add-Artifact $filteredPath 'logcat lines mentioning the app/model/listener'
    $fatalLines = @(($logText -split "`r?`n") | Where-Object { $_ -match 'FATAL EXCEPTION' })
    Add-Check 'no_app_crash' ($(if ($fatalLines.Count -eq 0) { 'PASS' } else { 'FAIL' })) ("FATAL EXCEPTION lines=$($fatalLines.Count)" + $(if ($fatalLines.Count -gt 0) { ' :: ' + ($fatalLines[0..([Math]::Min(4, $fatalLines.Count - 1))] -join ' | ') } else { '' }))

    # model load hints from logcat (not a substitute for DB evidence)
    $onnxMentions = @($appLogLines | Where-Object { $_ -match 'onnx|Onnx|model|Model|classifier|Classifier' })
    if ($onnxMentions.Count -gt 0) {
        Set-Content -LiteralPath (Join-Path $script:OutDir 'logcat_model.txt') -Value ($onnxMentions -join "`n") -Encoding UTF8
        Add-Artifact (Join-Path $script:OutDir 'logcat_model.txt') 'logcat model-related lines'
    }

    # list app databases and shared prefs
    $dbList = Invoke-Shell "run-as $($script:Package) ls -l databases"
    Write-Log "databases: $($dbList.Output -replace "`r?`n", ' | ')"
    $dbDir = Join-Path $script:OutDir 'device_db'
    New-Item -ItemType Directory -Force -Path $dbDir | Out-Null
    $pulledDb = $null
    $remoteDbs = @('adeona.db', 'adeona.db-wal', 'adeona.db-shm')
    foreach ($f in $remoteDbs) {
        if ($dbList.Output -notmatch [regex]::Escape($f)) { continue }
        $local = Join-Path $dbDir $f
        $cp = Copy-RunAsFile -RemotePath "databases/$f" -LocalPath $local
        Write-Log "pull $f -> ok=$($cp.Ok) bytes=$($cp.Bytes) err=$($cp.Error)"
        if ($cp.Ok) {
            Add-Artifact $local "app database file $f"
            if ($f -eq 'adeona.db') { $pulledDb = $local }
        }
    }
    if ($pulledDb) {
        $dbJson = Join-Path $script:OutDir 'db_dump.json'
        $pyOut = & $PythonExe (Join-Path $PSScriptRoot 'inspect_db.py') $pulledDb '--json-out' $dbJson 2>&1 | Out-String
        if (Test-Path -LiteralPath $dbJson) {
            Add-Artifact $dbJson 'SQLite inspector output (all tables, rows)'
            try {
                $db = Get-Content -LiteralPath $dbJson -Raw -Encoding UTF8 | ConvertFrom-Json
                $dbOk = [bool]$db.ok
                Add-Check 'db_pull_and_parse' ($(if ($dbOk) { 'PASS' } else { 'FAIL' })) "tables=$((@($db.tables.PSObject.Properties.Name)) -join ',')"
                if ($dbOk) {
                    # flattened rows for evidence matching
                    $allRows = @()
                    foreach ($prop in $db.tables.PSObject.Properties) {
                        foreach ($row in @($prop.Value.rows)) {
                            $allRows += [pscustomobject]@{ table = $prop.Name; row = $row }
                        }
                    }
                    # match rows by title/body substring against each test
                    $dbEvidence = @()
                    foreach ($t in $tests) {
                        $needleTitle = $t.title
                        $needleBody = $t.body.Substring(0, [Math]::Min(14, $t.body.Length))
                        $matches = @($allRows | Where-Object {
                                $json = ($_.row | ConvertTo-Json -Depth 5 -Compress)
                                ($json -match [regex]::Escape($needleTitle)) -or ($json -match [regex]::Escape($needleBody))
                            })
                        foreach ($m in $matches) {
                            $json = ($m.row | ConvertTo-Json -Depth 5 -Compress)
                            $dbEvidence += [pscustomobject]@{ test = $t.name; table = $m.table; row = $m.row }
                        }
                        $tr = $script:TestResults | Where-Object { $_.name -eq $t.name }
                        if ($tr) { $tr | Add-Member -NotePropertyName 'db_rows' -NotePropertyValue @($matches | ForEach-Object { $_.row }) -Force }
                    }
                    # Fast cancel can remove the notification before the first dumpsys poll (expected for ads).
                    # Promote UNVERIFIED ad cases to PASS only when the notification is absent AND SQLite has a matching BLOCKED row.
                    foreach ($tr in $script:TestResults) {
                        if ($tr.expect -ne 'blocked' -or $tr.status -ne 'UNVERIFIED') { continue }
                        if ($tr.still_present_after_wait) { continue }
                        $blockedDb = @($tr.db_rows | Where-Object { $_.action -eq 'BLOCKED' })
                        if ($blockedDb.Count -gt 0) {
                            $tr.status = 'PASS'
                            $tr.detail = "not present in dumpsys at first poll (cancel-before-poll); DB BLOCKED x$($blockedDb.Count): " + (($blockedDb | ForEach-Object { "id=$($_.id) p=$($_.ad_probability) reason=$($_.reason)" }) -join '; ')
                            $chk = $script:Checks | Where-Object { $_.name -eq "notify_$($tr.name)" } | Select-Object -First 1
                            if ($chk) {
                                $chk.status = 'PASS'
                                $chk.detail = "expected=blocked(revoked); observed=cancelled-before-first-poll; DB BLOCKED x$($blockedDb.Count); $($tr.detail)"
                            }
                        }
                    }
                    $dbEvidencePath = Join-Path $script:OutDir 'db_matches.json'
                    Set-Content -LiteralPath $dbEvidencePath -Value ($dbEvidence | ConvertTo-Json -Depth 8) -Encoding UTF8
                    Add-Artifact $dbEvidencePath 'rows matching QA test notifications'
                    $dbCount = @($dbEvidence).Count
                    Add-Check 'db_rows_for_test_notifications' ($(if ($dbCount -gt 0) { 'PASS' } else { 'WARN' })) "matching rows=$dbCount (normal messages may be unrecorded by design: storeAllowedHistory=false)"
                    # check blocked rows show BLOCKED action
                    $blockedRows = @($dbEvidence | Where-Object { (($_ | ConvertTo-Json -Depth 6 -Compress) -match 'BLOCKED') })
                    Add-Check 'db_blocked_rows_linked' ($(if ($blockedRows.Count -gt 0) { 'PASS' } else { 'UNVERIFIED' })) "blocked rows linked to QA tests=$($blockedRows.Count)"
                    $reasons = @($dbEvidence | ForEach-Object { $_.row } | ForEach-Object { if ($_.PSObject.Properties['reason']) { $_.reason } } | Where-Object { $_ } | Select-Object -Unique)
                    if ($reasons.Count -gt 0) {
                        Add-Check 'db_reason_text' 'INFO' ($reasons -join ' | ')
                    }
                }
            } catch {
                Add-Check 'db_pull_and_parse' 'FAIL' "JSON parse: $($_.Exception.Message)"
            }
        } else {
            Add-Check 'db_pull_and_parse' 'FAIL' "inspect_db.py produced no output: $pyOut"
        }
    } else {
        Add-Check 'db_pull_and_parse' 'UNVERIFIED' "no readable adeona.db via run-as; ls databases: $($dbList.Output)"
    }

    # shared prefs evidence
    $prefsList = Invoke-Shell "run-as $($script:Package) ls shared_prefs"
    if ($prefsList.Ok -and $prefsList.Output) {
        $prefDir = Join-Path $script:OutDir 'device_prefs'
        New-Item -ItemType Directory -Force -Path $prefDir | Out-Null
        foreach ($f in @(($prefsList.Output -split "`r?`n") | Where-Object { $_ -match '\.xml$' })) {
            $local = Join-Path $prefDir $f.Trim()
            $cp = Copy-RunAsFile -RemotePath "shared_prefs/$($f.Trim())" -LocalPath $local
            if ($cp.Ok) { Add-Artifact $local "shared prefs $($f.Trim())" }
        }
    }

    # ---------- Shizuku degradation evidence ----------
    $shizukuPkg = Invoke-Shell 'pm list packages moe.shizuku.privileged.api'
    $shizukuAbsent = -not ($shizukuPkg.Output -match 'package:moe\.shizuku')
    $shizukuTextFound = ($homeAll -match 'Shizuku')
    if ($shizukuAbsent) {
        $degradedText = ($homeTexts | Where-Object { $_ -match 'Shizuku|未安装|未运行|未授权|不可用|修复|授权' }) -join ' | '
        Add-Check 'shizuku_unavailable_degradation' ($(if ($shizukuTextFound -and $fatalLines.Count -eq 0) { 'PASS' } else { 'UNVERIFIED' })) "Shizuku package absent; app stayed alive; Home texts: $degradedText"
    } else {
        Add-Check 'shizuku_unavailable_degradation' 'UNVERIFIED' 'Shizuku package appears installed on device; rather than assume unavailability, check dashboard state manually'
    }

    # export feedback JSONL check via UI not attempted here (needs interaction); leave to JVM tests
    $aiModelText = ($homeTexts | Where-Object { $_ -match 'AI|模型|分类|就绪|加载' }) -join ' | '
    Add-Check 'ui_model_status_text' ($(if ($aiModelText) { 'INFO' } else { 'UNVERIFIED' })) $(if ($aiModelText) { $aiModelText } else { 'no AI/model status text found on Home' })

    Write-Log 'smoke run finished'
}
catch {
    $msg = $_.Exception.Message
    Write-Host "[ERROR] $msg"
    if (-not ($script:Checks | Where-Object { $_.status -eq 'FAIL' })) {
        Add-Check 'smoke_run' 'FAIL' $msg
    }
}
finally {
    # Always dump final logcat if device is usable
    if ($script:Serial) {
        try {
            $last = Invoke-Adb -AdbArgs @('logcat', '-d', '-v', 'threadtime')
            if ($last.Ok) {
                $lp = Join-Path $script:OutDir 'logcat.txt'
                if (-not (Test-Path -LiteralPath $lp)) { Set-Content -LiteralPath $lp -Value $last.Output -Encoding UTF8; Add-Artifact $lp 'final logcat dump' }
            }
        } catch { }
    }

    $fail = @($script:Checks | Where-Object { $_.status -eq 'FAIL' }).Count
    $pass = @($script:Checks | Where-Object { $_.status -eq 'PASS' }).Count
    $unverified = @($script:Checks | Where-Object { $_.status -eq 'UNVERIFIED' }).Count
    $summary = [pscustomobject]@{
        generated_at = (Get-Date).ToString('o')
        started_at = $script:StartedAt.ToString('o')
        serial = $script:Serial
        avd = $Avd
        apk = $script:ApkPath
        apk_sha256 = if (Test-Path -LiteralPath $script:ApkPath) { (Get-FileHash -LiteralPath $script:ApkPath -Algorithm SHA256).Hash.ToLower() } else { $null }
        emulator_started_by_script = $script:StartedEmulator
        checks = $script:Checks
        notifications = $script:TestResults
        ui = $script:UiSnapshots
        artifacts = $script:Artifacts
        summary = [pscustomobject]@{ pass = $pass; fail = $fail; unverified = $unverified }
    }
    $summary | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $script:ResultPath -Encoding UTF8
    Write-Log "result written: $($script:ResultPath) (pass=$pass fail=$fail unverified=$unverified)"

    if ($script:StartedEmulator -and -not $KeepRunning -and $script:Serial) {
        Write-Log "stopping emulator $($script:Serial)"
        Invoke-Adb -AdbArgs @('emu', 'kill') | Out-Null
    }
}

if ($fail -gt 0) { exit 1 } elseif ($pass -eq 0) { exit 2 } else { exit 0 }
