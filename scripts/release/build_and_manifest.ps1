#requires -Version 5.1
<#
.SYNOPSIS
Builds (or accepts) the ADeona debug APK, computes its SHA-256/size, and writes update/client.json.

.DESCRIPTION
Without -ApkPath the script runs `gradlew --no-daemon :app:assembleDebug` and uses
app/build/outputs/apk/debug/app-debug.apk. With -ApkPath it skips Gradle and uses the supplied APK.
The release APK is staged as dist/release/ADeona-v<version>.apk unless -SkipStage is given.
Version defaults to versionName/versionCode from app/build.gradle.kts; explicit -Version or
-VersionCode values override the manifest values and must match the APK being published.

The manifest URL assumes a GitHub Release tagged client-v<version> with asset
ADeona-v<version>.apk. This script only writes manifest data; it does not upload or push.
#>
[CmdletBinding()]
param(
    [string]$ApkPath = "",
    [string]$Version = "",
    [int]$VersionCode = 0,
    [string]$Notes = "",
    [string]$PublishedAt = "",
    [string]$Owner = "kaixuanjun",
    [string]$Repo = "ADeona",
    [string]$OutputPath = "",
    [string]$StageDir = "",
    [switch]$SkipStage,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = $PSScriptRoot
$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $scriptDir "..\.."))
$gradleFile = Join-Path $repoRoot "app\build.gradle.kts"

function Get-GradleVersions {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Gradle file not found: $Path"
    }
    $text = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    $nameMatch = [regex]::Match($text, '(?m)^\s*versionName\s*=\s*"([^"]+)"')
    $codeMatch = [regex]::Match($text, '(?m)^\s*versionCode\s*=\s*(\d+)')
    if (-not $nameMatch.Success -or -not $codeMatch.Success) {
        throw "Could not read versionName/versionCode from $Path"
    }
    return @{
        VersionName = $nameMatch.Groups[1].Value
        VersionCode = [int64]$codeMatch.Groups[1].Value
    }
}

function Test-GitHubName {
    param([string]$Value, [string]$Label)

    if ([string]::IsNullOrWhiteSpace($Value) -or $Value -notmatch '^[A-Za-z0-9_.-]+$' -or $Value -eq "." -or $Value -eq "..") {
        throw "$Label is not a valid GitHub owner/repository name: '$Value'"
    }
}

function Resolve-OutputPath {
    param([string]$Path)

    if ([string]::IsNullOrWhiteSpace($Path)) {
        throw "Output path must not be empty."
    }
    if ([System.IO.Path]::IsPathRooted($Path)) {
        return [System.IO.Path]::GetFullPath($Path)
    }
    $base = (Get-Location).ProviderPath
    return [System.IO.Path]::GetFullPath((Join-Path $base $Path))
}

$gradleVersions = Get-GradleVersions -Path $gradleFile

if ([string]::IsNullOrWhiteSpace($Version)) {
    $resolvedVersion = [string]$gradleVersions.VersionName
} else {
    $resolvedVersion = $Version.Trim()
    if ($resolvedVersion.StartsWith("v")) {
        $resolvedVersion = $resolvedVersion.Substring(1)
    }
    if ($resolvedVersion -ne [string]$gradleVersions.VersionName) {
        Write-Warning ("Version override '$resolvedVersion' differs from app/build.gradle.kts versionName '{0}'. Ensure the APK metadata matches." -f $gradleVersions.VersionName)
    }
}
if ($resolvedVersion -notmatch '^[0-9A-Za-z][0-9A-Za-z._+-]{0,63}$') {
    throw "Unsupported version name: '$resolvedVersion'"
}

if ($PSBoundParameters.ContainsKey("VersionCode")) {
    if ($VersionCode -le 0 -or $VersionCode -gt 2100000000) {
        throw "VersionCode must be between 1 and 2100000000."
    }
    $resolvedCode = [int64]$VersionCode
    if ($resolvedCode -ne [int64]$gradleVersions.VersionCode) {
        Write-Warning ("VersionCode override {0} differs from app/build.gradle.kts versionCode {1}. Ensure the APK metadata matches." -f $resolvedCode, $gradleVersions.VersionCode)
    }
} else {
    $resolvedCode = [int64]$gradleVersions.VersionCode
}
if ($resolvedCode -le 0 -or $resolvedCode -gt 2100000000) {
    throw "VersionCode must be between 1 and 2100000000."
}

Test-GitHubName -Value $Owner -Label "Owner"
Test-GitHubName -Value $Repo -Label "Repo"

if (-not [string]::IsNullOrWhiteSpace($Notes)) {
    $resolvedNotes = $Notes.Trim()
} else {
    $resolvedNotes = "ADeona v$resolvedVersion"
}

$sourceApk = ""
if ([string]::IsNullOrWhiteSpace($ApkPath)) {
    $gradleBat = Join-Path $repoRoot "gradlew.bat"
    $gradleShell = Join-Path $repoRoot "gradlew"
    if (Test-Path -LiteralPath $gradleBat -PathType Leaf) {
        $gradleCmd = $gradleBat
    } elseif (Test-Path -LiteralPath $gradleShell -PathType Leaf) {
        $gradleCmd = $gradleShell
    } else {
        throw "Gradle wrapper not found in $repoRoot"
    }

    Write-Host "Building debug APK with $gradleCmd ..."
    Push-Location -LiteralPath $repoRoot
    try {
        & $gradleCmd --no-daemon :app:assembleDebug | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "Gradle build failed with exit code $LASTEXITCODE."
        }
    } finally {
        Pop-Location
    }
    $sourceApk = Join-Path $repoRoot "app\build\outputs\apk\debug\app-debug.apk"
} else {
    $resolvedSource = Resolve-Path -LiteralPath $ApkPath -ErrorAction Stop
    if (-not $resolvedSource.Provider.Name.Equals("FileSystem", [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "ApkPath must be a file-system path: $ApkPath"
    }
    $sourceApk = $resolvedSource.ProviderPath
}

if (-not (Test-Path -LiteralPath $sourceApk -PathType Leaf)) {
    throw "APK not found: $sourceApk"
}
$sourceItem = Get-Item -LiteralPath $sourceApk
if ($sourceItem.Length -le 0) {
    throw "APK is empty: $sourceApk"
}
if ($sourceItem.Extension -ne ".apk") {
    throw "Expected an .apk file: $sourceApk"
}

$apkName = "ADeona-v$resolvedVersion.apk"
$releaseTag = "client-v$resolvedVersion"
$apkUrl = "https://github.com/$Owner/$Repo/releases/download/$releaseTag/$apkName"

$artifactPath = $sourceApk
$stagedPath = $null
if (-not $SkipStage) {
    if ([string]::IsNullOrWhiteSpace($StageDir)) {
        $stageFull = Join-Path $repoRoot "dist\release"
    } else {
        $stageFull = Resolve-OutputPath -Path $StageDir
    }
    if (-not (Test-Path -LiteralPath $stageFull -PathType Container)) {
        New-Item -ItemType Directory -Force -Path $stageFull | Out-Null
    }
    $stagedPath = Join-Path $stageFull $apkName
    $sameFile = [string]::Equals($sourceApk, $stagedPath, [System.StringComparison]::OrdinalIgnoreCase)
    if (-not $sameFile) {
        Copy-Item -LiteralPath $sourceApk -Destination $stagedPath -Force
    }
    $artifactPath = $stagedPath
    $artifactItem = Get-Item -LiteralPath $artifactPath
    if ($artifactItem.Length -ne $sourceItem.Length) {
        throw "Staged APK size differs from source APK: $artifactPath"
    }
}

$sha256 = (Get-FileHash -LiteralPath $artifactPath -Algorithm SHA256).Hash.ToLowerInvariant()
$sizeBytes = (Get-Item -LiteralPath $artifactPath).Length

$manifestPath = if ([string]::IsNullOrWhiteSpace($OutputPath)) {
    Join-Path $repoRoot "update\client.json"
} else {
    Resolve-OutputPath -Path $OutputPath
}

$oldManifest = $null
if (Test-Path -LiteralPath $manifestPath -PathType Leaf) {
    try {
        $oldManifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        throw "Cannot parse existing manifest ${manifestPath}: $($_.Exception.Message)"
    }
    if ($null -ne $oldManifest) {
        $oldCodeProperty = $oldManifest.PSObject.Properties["versionCode"]
        if ($null -ne $oldCodeProperty -and $null -ne $oldCodeProperty.Value) {
            $oldCode = [int64]$oldCodeProperty.Value
            if (-not $Force) {
                if ($resolvedCode -lt $oldCode) {
                    throw "Refusing downgrade: versionCode $resolvedCode is below published $oldCode. Use -Force to override."
                }
                $oldVersionProperty = $oldManifest.PSObject.Properties["versionName"]
                $oldVersion = if ($null -ne $oldVersionProperty -and $null -ne $oldVersionProperty.Value) { [string]$oldVersionProperty.Value } else { "" }
                if ($resolvedCode -eq $oldCode -and -not [string]::IsNullOrWhiteSpace($oldVersion) -and $oldVersion -ne $resolvedVersion) {
                    throw "Refusing versionCode $oldCode with versionName '$resolvedVersion' because published manifest uses '$oldVersion'. Bump versionCode/versionName or use -Force."
                }
                # Rebuilding the same versionName is allowed: debug APKs are not byte-reproducible
                # (for example, a fresh runner debug keystore changes the SHA-256).
            }
        }
    }
}

if ([string]::IsNullOrWhiteSpace($PublishedAt)) {
    $resolvedPublishedAt = [DateTimeOffset]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", [System.Globalization.CultureInfo]::InvariantCulture)
} else {
    $parsedDate = [DateTimeOffset]::MinValue
    $styles = [System.Globalization.DateTimeStyles]::AssumeUniversal -bor [System.Globalization.DateTimeStyles]::AdjustToUniversal
    if (-not [DateTimeOffset]::TryParse($PublishedAt, [System.Globalization.CultureInfo]::InvariantCulture, $styles, [ref]$parsedDate)) {
        throw "PublishedAt must be an ISO-8601 date-time: $PublishedAt"
    }
    $resolvedPublishedAt = $parsedDate.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", [System.Globalization.CultureInfo]::InvariantCulture)
}

$manifest = [ordered]@{
    versionCode = $resolvedCode
    versionName = $resolvedVersion
    apkUrl = $apkUrl
    sha256 = $sha256
    sizeBytes = $sizeBytes
    notes = $resolvedNotes
    publishedAt = $resolvedPublishedAt
}
$json = $manifest | ConvertTo-Json -Depth 5
$manifestDir = [System.IO.Path]::GetDirectoryName($manifestPath)
if (-not [string]::IsNullOrWhiteSpace($manifestDir) -and -not (Test-Path -LiteralPath $manifestDir -PathType Container)) {
    New-Item -ItemType Directory -Force -Path $manifestDir | Out-Null
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($manifestPath, ($json + "`n"), $utf8NoBom)

[pscustomobject]@{
    VersionName = $resolvedVersion
    VersionCode = $resolvedCode
    SourceApkPath = $sourceApk
    ArtifactPath = $artifactPath
    StagedApkPath = $stagedPath
    Sha256 = $sha256
    SizeBytes = $sizeBytes
    ManifestPath = $manifestPath
    ReleaseTag = $releaseTag
    ApkUrl = $apkUrl
}
