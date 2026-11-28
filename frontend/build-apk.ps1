param(
    [ValidateSet("debug", "release")]
    [string]$BuildType = "debug"
)

$ErrorActionPreference = "Stop"
$FrontendDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$AndroidDir = Join-Path $FrontendDir "android"

# Auto-configure Temurin JDK 21 and Android SDK if not already set
if (-not $env:JAVA_HOME) {
    $temurin21 = Get-ChildItem "C:\Program Files\Eclipse Adoptium\jdk-21*" -Directory -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($temurin21) {
        $env:JAVA_HOME = $temurin21.FullName
        $env:PATH = "$($env:JAVA_HOME)\bin;$($env:PATH)"
    }
}
if (-not $env:ANDROID_HOME -and (Test-Path "$env:LOCALAPPDATA\Android\Sdk")) {
    $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
    $env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
}

Write-Host "1/3 Building Nexus web bundle..." -ForegroundColor Cyan
Set-Location $FrontendDir
npm run build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "2/3 Syncing Capacitor Android project..." -ForegroundColor Cyan
npx cap sync android
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "3/3 Compiling Android $BuildType APK..." -ForegroundColor Cyan
Set-Location $AndroidDir
$task = if ($BuildType -eq "release") { "assembleRelease" } else { "assembleDebug" }
.\gradlew.bat $task
exit $LASTEXITCODE
