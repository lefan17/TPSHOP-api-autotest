[CmdletBinding()]
param(
    [ValidateSet('Status', 'Check', 'Apply', 'Revert')]
    [string]$Action = 'Status',
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
$patchRel = 'patches/tpshop-app-d4-d5.patch'
$patchSha256 = 'B7101C8363869EF333273C8BED5AEF30D7B4EB4D9E8A79AECCF9D43B7125B08D'
$files = @(
    @{
        Path  = '_app/www/application/mobile/controller/Goods.php'
        Base  = '3626000D7BE91C56984E1C45C0B44C48108821C2044C6961D97E0E87AB93A3D9'
        Fixed = '9B5C502088EB52985935B2B76EF9C6D1C61A066351743A5BDB9DC21FE27FF66E'
    }
    @{
        Path  = '_app/www/application/mobile/controller/Cart.php'
        Base  = '724A30AE3A325FEAA698B706A7824131426212244D3F3E03EED86FA6F17FA88A'
        Fixed = '617810A885BB3E2052D0BE344F2F5E8C8E45D0C8BAF181A3D02665930CC0419C'
    }
    @{
        Path  = '_app/www/application/home/controller/Cart.php'
        Base  = '69BBBF105F119EEC87474A416496629BF0BDF310B25E6ACFE0F563B736CAFBC0'
        Fixed = 'D1BDBE315A4A7D06DF276524A4DDD576D4D567128D5BBAB95F42B5A8B612117E'
    }
    @{
        Path  = '_app/www/application/common/logic/CartLogic.php'
        Base  = '665CA7E4F31B358ECDF271C1D5D1DCF60EEBE6C4D5B3721778C33F91469323CB'
        Fixed = '163612ED396A9F11989D250FF7DA3069986F6723B6C337043DDAE0154C7245F6'
    }
)

function Get-FileStates {
    $rows = @()
    foreach ($f in $files) {
        $full = Join-Path $RepoRoot ($f.Path -replace '/', [IO.Path]::DirectorySeparatorChar)
        $exists = Test-Path -LiteralPath $full -PathType Leaf
        $hash = ''
        if ($exists) {
            $hash = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToUpperInvariant()
        }
        $state = 'unknown'
        if (-not $exists) {
            $state = 'missing'
        } elseif ($hash -eq $f.Base) {
            $state = 'base'
        } elseif ($hash -eq $f.Fixed) {
            $state = 'fixed'
        }
        $rows += [pscustomobject]@{
            File  = $f.Path
            Full  = $full
            State = $state
            Sha256 = $hash
            Base  = $f.Base
            Fixed = $f.Fixed
        }
    }
    return $rows
}

function Get-OverallState {
    param([object[]]$Rows)
    if (@($Rows | Where-Object { $_.State -in @('unknown', 'missing') }).Count -gt 0) {
        return 'DRIFT'
    }
    $baseCount = @($Rows | Where-Object { $_.State -eq 'base' }).Count
    if ($baseCount -eq $Rows.Count) { return 'BASE' }
    if ($baseCount -eq 0) { return 'FIXED' }
    return 'DRIFT'
}

function Show-States {
    param([object[]]$Rows)
    foreach ($row in $Rows) {
        Write-Host ("{0,-7} {1}  {2}" -f $row.State, $row.Sha256, $row.File)
    }
}

function Invoke-GitApply {
    param([string[]]$GitApplyArgs)
    $oldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = & git -C $RepoRoot -c core.autocrlf=true apply @GitApplyArgs 2>&1
        $code = $LASTEXITCODE
        foreach ($line in @($output)) { Write-Host $line }
        return $code
    } finally {
        $ErrorActionPreference = $oldPreference
    }
}

if (-not (Test-Path -LiteralPath $RepoRoot -PathType Container)) {
    Write-Host "ERROR: RepoRoot not found: $RepoRoot"
    exit 2
}
$RepoRoot = (Resolve-Path -LiteralPath $RepoRoot).Path.TrimEnd('\', '/')
$patchPath = Join-Path $RepoRoot ($patchRel -replace '/', [IO.Path]::DirectorySeparatorChar)
if (-not (Test-Path -LiteralPath $patchPath -PathType Leaf)) {
    Write-Host "ERROR: patch not found: $patchPath"
    exit 2
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host 'ERROR: git is not available in PATH.'
    exit 2
}
# 记录值对应 Git blob 的 LF 字节。Windows 工作区常被 core.autocrlf
# 转成 CRLF，直接 Get-FileHash 会把同一份补丁误判为哈希漂移。
$patchText = [IO.File]::ReadAllText($patchPath)
$patchCanonical = $patchText -replace "`r`n", "`n"
$patchBytes = [Text.UTF8Encoding]::new($false).GetBytes($patchCanonical)
$actualPatchHash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($patchBytes))
Write-Host "PATCH_SHA256=$actualPatchHash"
if ($actualPatchHash -ne $patchSha256) {
    Write-Host 'ERROR: patch SHA-256 does not match the recorded checksum; refusing to continue.'
    exit 2
}

$rows = @(Get-FileStates)
$overall = Get-OverallState -Rows $rows
Write-Host "REPO_ROOT=$RepoRoot"
Show-States -Rows $rows
Write-Host "OVERALL_STATE=$overall"

if ($Action -eq 'Status') {
    exit 0
}

if ($overall -eq 'DRIFT') {
    Write-Host 'REFUSED: one or more target files do not match the recorded BASE or FIXED hashes.'
    Write-Host '         Restore the expected _app baseline first, or merge the patch manually.'
    exit 2
}

function Backup-Files {
    param([object[]]$Rows, [string]$Tag)
    $ts = Get-Date -Format 'yyyyMMddTHHmmss'
    $created = @()
    foreach ($row in $Rows) {
        $backup = "$($row.Full).bak-$Tag-$ts"
        Copy-Item -LiteralPath $row.Full -Destination $backup
        $created += [pscustomobject]@{ Original = $row.Full; Backup = $backup }
    }
    return $created
}

function Restore-Backups {
    param([object[]]$Backups)
    foreach ($b in $Backups) {
        Copy-Item -LiteralPath $b.Backup -Destination $b.Original -Force
    }
}

if ($Action -eq 'Check') {
    if ($overall -eq 'BASE') {
        $code = Invoke-GitApply @('--check', '--', $patchRel)
        if ($code -ne 0) {
            Write-Host 'CHECK_FAILED: patch does not apply cleanly to BASE files.'
            exit 2
        }
        Write-Host 'CHECK_OK: patch applies cleanly to BASE state.'
        exit 0
    }
    $code = Invoke-GitApply @('--reverse', '--check', '--', $patchRel)
    if ($code -ne 0) {
        Write-Host 'CHECK_FAILED: reverse patch does not apply cleanly to FIXED files.'
        exit 2
    }
    Write-Host 'CHECK_OK: reverse patch applies cleanly to FIXED state.'
    exit 0
}

if ($Action -eq 'Apply') {
    if ($overall -eq 'FIXED') {
        Write-Host 'ALREADY_APPLIED: all target files match FIXED hashes; nothing changed.'
        exit 0
    }
    $code = Invoke-GitApply @('--check', '--', $patchRel)
    if ($code -ne 0) {
        Write-Host 'REFUSED: patch does not apply cleanly to BASE files; nothing changed.'
        exit 2
    }
    $backups = @(Backup-Files -Rows $rows -Tag 'patch')
    $code = Invoke-GitApply @('--', $patchRel)
    if ($code -ne 0) {
        Restore-Backups -Backups $backups
        Write-Host 'ERROR: git apply failed; original files restored from backups.'
        exit 2
    }
    $afterRows = @(Get-FileStates)
    if ((Get-OverallState -Rows $afterRows) -ne 'FIXED') {
        Restore-Backups -Backups $backups
        Write-Host 'ERROR: post-apply hash verification failed; original files restored from backups.'
        exit 2
    }
    Write-Host 'APPLIED: all target files match FIXED hashes.'
    foreach ($b in $backups) { Write-Host "BACKUP=$($b.Backup)" }
    exit 0
}

if ($Action -eq 'Revert') {
    if ($overall -eq 'BASE') {
        Write-Host 'ALREADY_BASE: all target files match BASE hashes; nothing changed.'
        exit 0
    }
    $code = Invoke-GitApply @('--reverse', '--check', '--', $patchRel)
    if ($code -ne 0) {
        Write-Host 'REFUSED: reverse patch does not apply cleanly to FIXED files; nothing changed.'
        exit 2
    }
    $backups = @(Backup-Files -Rows $rows -Tag 'patch-revert')
    $code = Invoke-GitApply @('--reverse', '--', $patchRel)
    if ($code -ne 0) {
        Restore-Backups -Backups $backups
        Write-Host 'ERROR: git apply --reverse failed; original FIXED files restored from backups.'
        exit 2
    }
    $afterRows = @(Get-FileStates)
    if ((Get-OverallState -Rows $afterRows) -ne 'BASE') {
        Restore-Backups -Backups $backups
        Write-Host 'ERROR: post-revert hash verification failed; FIXED files restored from backups.'
        exit 2
    }
    Write-Host 'REVERTED: all target files match BASE hashes.'
    foreach ($b in $backups) { Write-Host "BACKUP=$($b.Backup)" }
    exit 0
}
