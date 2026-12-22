#requires -Version 7.0
<#
.SYNOPSIS
    构建 ADeona debug APK。
.DESCRIPTION
    优先使用 Gradle Wrapper；如果本机没有可用的 JDK 17/21，会明确提示。
    产物：app/build/outputs/apk/debug/app-debug.apk
#>
[CmdletBinding()]
param(
    [switch]$Clean,
    [switch]$NoDaemon = $true
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $env:JAVA_HOME -or -not (Test-Path (Join-Path $env:JAVA_HOME 'bin\java.exe'))) {
    $candidates = @(
        'C:\Program Files\Microsoft\jdk-21.0.7.6-hotspot',
        'C:\Program Files\Android\Android Studio\jbr',
        'C:\Program Files\Java\jdk-17'
    )
    $jdk = $candidates | Where-Object { Test-Path (Join-Path $_ 'bin\java.exe') } | Select-Object -First 1
    if (-not $jdk) {
        throw '未找到 JDK 17/21。请安装 Android Studio 或 Microsoft Build of OpenJDK 21，并设置 JAVA_HOME。'
    }
    $env:JAVA_HOME = $jdk
}

if (-not (Test-Path 'local.properties')) {
    $sdk = $env:ANDROID_HOME
    if (-not $sdk) { $sdk = $env:ANDROID_SDK_ROOT }
    if (-not $sdk) { $sdk = 'C:\Android\Sdk' }
    if (-not (Test-Path $sdk)) {
        throw "未找到 Android SDK：$sdk。请设置 ANDROID_HOME 或编辑 local.properties。"
    }
    "sdk.dir=$($sdk -replace '\\', '\\')" | Set-Content -Encoding ASCII 'local.properties'
}

$argsList = @('--no-daemon', 'assembleDebug')
if ($Clean) { $argsList = @('--no-daemon', 'clean', 'assembleDebug') }

Write-Host "JAVA_HOME = $env:JAVA_HOME"
& (Join-Path $root 'gradlew.bat') @argsList
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$apk = Join-Path $root 'app\build\outputs\apk\debug\app-debug.apk'
if (-not (Test-Path $apk)) { throw "构建结束但未找到 APK：$apk" }
$size = (Get-Item $apk).Length / 1MB
Write-Host ("APK: {0} ({1:N1} MB)" -f $apk, $size)
