# Starts the SDK's own campaign run: an interactive agent session in this checkout, in this window, with every
# permission prompt off and its goal set. The run starts only when the operator starts it, and ends when its window
# closes, it crashes or the machine restarts: nothing here, or anywhere in the SDK, starts or resumes it on its own.
#
#   pwsh scripts/start-run.ps1                    start the run in Claude Code (claude-opus-4-6)
#   pwsh scripts/start-run.ps1 -Runner agy        start it in Antigravity on Gemini 4 Neon (the Gemini runner)
#   pwsh scripts/start-run.ps1 -InstallShortcut   put "Conclave-SDK Claude campaign" and "Conclave-SDK Gemini campaign"
#                                                 on the desktop, each running the line above for its runner
#   pwsh scripts/start-run.ps1 -DryRun            print what would run or be written, and change nothing
#   pwsh scripts/start-run.ps1 -Model sonnet      start on another model
#   pwsh scripts/start-run.ps1 -Effort high       start the run at another effort (default medium)
#   pwsh scripts/start-run.ps1 -TakeOver          take over a held run guard without being asked
#
# Each shortcut's icon is the SDK's mark (assets/brand/conclave-sdk.ico) with its runner's badge in the corner:
# rendered on this machine into %LOCALAPPDATA%\Conclave-SDK by the launchers kit's stdlib renderer
# (kits/launchers/templates/scripts/campaign-icon.py), never into the repository.
#
# The goal is a Claude Code /goal, which is checked after every turn: the plan finished through the process-plan
# skill. That skill starts the run guard itself (scripts/campaign_guard.py and a heartbeat inside the session), so this
# file starts no guard.
#
# Two sessions must never write to one tree. When a guard from an earlier session is held, this file names that
# session and waits for Enter (or takes -TakeOver as the answer), and only then is the new session told it may take
# the run over from that one session. When no guard is held, the new session is told the opposite: a guard it then
# finds belongs to another live run, and it must start nothing. So two launches at once cannot both take the run.
#
# The Claude runner's model is `claude-opus-4-6`, and its effort is medium, passed as --effort so the user's own
# interactive default (effortLevel in settings.json) never decides a campaign's cost. The Gemini runner's default model
# is gemini-4-neon-<effort> (Gemini 4 Neon, owner 2026-11-21, replacing Orchestrator (Carbon), supporting low, medium,
# high, and xhigh). Checked on agy 1.5.20: Antigravity carries effort in the model name (-<effort>) and rejects --effort
# on suffixed models, and Orchestrator models manage effort internally, so --effort is never passed to agy.
#
# The session signs in with the long-lived token (`claude setup-token`, valid one year) kept in the user variable
# CLAUDE_CODE_OAUTH_TOKEN. A window opened before the token was stored does not have it yet, so it is read from the
# user's own variables here. When none is stored, the session uses the claude.ai sign-in and the start goes ahead.
# The token is never printed, and this file never creates or changes one.
#
# This file belongs to the SDK alone: it is not part of a kit and is never installed in a project.
param(
  [ValidateSet('claude', 'agy')]
  [string]$Runner = 'claude',
  [switch]$InstallShortcut,
  [switch]$DryRun,
  [switch]$TakeOver,
  [string]$ShortcutDir = [Environment]::GetFolderPath('Desktop'),
  [string]$Model = '',
  [ValidateSet('low', 'medium', 'high', 'xhigh', 'max')]
  [string]$Effort = 'medium',
  [string]$IconDir = '',
  [string]$UserEnvKey = 'HKCU:\Environment',
  [string]$Goal = '',
  # The four below exist for the tests: stand-ins for claude, agy and wt.exe ('none' forces the pwsh fallback),
  # and a guard file outside the real build folder.
  [string]$ClaudePath = '',
  [string]$AgyPath = '',
  [string]$WtPath = '',
  [string]$GuardFile = ''
)
$ErrorActionPreference = 'Stop'
# The automations kit marks every process a scheduled task runs: a run starts only when its operator starts it.
if ($env:CONCLAVE_AUTOMATION -and -not $InstallShortcut) {
  "start refused: it came from the scheduled task $env:CONCLAVE_AUTOMATION, and a run starts only when its operator starts it"
  exit 2
}
$repo = Split-Path $PSScriptRoot
$tokenName = 'CLAUDE_CODE_OAUTH_TOKEN'
$effortLower = $Effort.ToLowerInvariant()
$hasExplicitModel = $PSBoundParameters.ContainsKey('Model')
$hasExplicitEffort = $PSBoundParameters.ContainsKey('Effort')
if ($Runner -eq 'agy') {
  if (-not $hasExplicitModel) { $Model = "gemini-4-neon-$effortLower" }
} elseif (-not $Model) {
  $Model = 'claude-opus-4-6'
}
if (-not $GuardFile) { $GuardFile = Join-Path $repo 'build\claude-campaign-guard.json' }

# Each runner's shortcut: its name is also the window title, so the operator can tell the campaigns apart.
$shortcuts = @(
  @{ Runner = 'claude'; Name = 'Conclave-SDK Claude campaign'; Icon = 'conclave-sdk-campaign-claude.ico'
     Description = 'Start the Conclave-SDK campaign in Claude Code (claude-opus-4-6)' },
  @{ Runner = 'agy'; Name = 'Conclave-SDK Gemini campaign'; Icon = 'conclave-sdk-campaign-gemini.ico'
     Description = 'Start the Conclave-SDK campaign in Google Antigravity on Gemini 4 Neon (medium effort)' }
)
$title = ($shortcuts | Where-Object { $_.Runner -eq $Runner }).Name

if ($InstallShortcut) {
  if (-not $IconDir) {
    if (-not $env:LOCALAPPDATA) { 'LOCALAPPDATA is not set: pass -IconDir to choose where icons are written'; exit 1 }
    $IconDir = Join-Path $env:LOCALAPPDATA 'Conclave-SDK'
  }
  $pwsh = (Get-Process -Id $PID).Path
  # Launch through Windows Terminal when installed so --title and --suppressApplicationTitle lock the tab and window
  # title to the campaign name; agy.exe otherwise overwrites the tab title with the workspace directory path.
  $wt = if ($WtPath -eq 'none') { $null }
        elseif ($WtPath) { $WtPath }
        else { (Get-Command wt.exe -CommandType Application -ErrorAction Ignore | Select-Object -First 1).Source }
  $brand = Join-Path $repo 'assets\brand\conclave-sdk.ico'
  $renderer = Join-Path $repo 'kits\launchers\templates\scripts\campaign-icon.py'
  # The one shortcut this file wrote before the runners split (2026-11-12), named for neither runner.
  $retired = @((Join-Path $ShortcutDir 'Conclave-SDK unattended run.lnk'),
              (Join-Path $ShortcutDir 'Conclave-SDK Codex campaign.lnk'))
  if ($DryRun) {
    foreach ($s in $shortcuts) {
      $pwshArgs = "-NoLogo -NoExit -NoProfile -File `"$PSCommandPath`" -Runner $($s.Runner)"
      $targetLine = if ($wt) { "$wt new-tab --title `"$($s.Name)`" --suppressApplicationTitle -d `"$repo`" `"$pwsh`" $pwshArgs" }
                    else { "$pwsh $pwshArgs" }
      "would write: $(Join-Path $ShortcutDir "$($s.Name).lnk")"
      "  target: $targetLine"
      "  icon: $(Join-Path $IconDir $s.Icon)"
    }
    foreach ($link in $retired) { if (Test-Path -LiteralPath $link) { "would remove: $link" } }
    exit 0
  }
  $python = (Get-Command python -CommandType Application -ErrorAction Ignore | Select-Object -First 1).Source
  if (-not $python) { 'python is not on PATH: install Python 3, then write the shortcuts again'; exit 1 }
  New-Item -ItemType Directory -Force $IconDir | Out-Null
  $staged = @()
  try {
    foreach ($s in $shortcuts) {
      $icon = Join-Path $IconDir $s.Icon
      & $python $renderer badge $brand $s.Runner $icon
      if ($LASTEXITCODE -ne 0) { throw "the icon for $($s.Name) could not be rendered" }
      $link = Join-Path $ShortcutDir "$($s.Name).lnk"
      $tempLink = Join-Path $ShortcutDir ".$($s.Name).$PID.tmp.lnk"
      $item = @{ Name = $s.Name; Link = $link; TempLink = $tempLink; Backup = "$link.$PID.bak"; HadOriginal = $false; Replaced = $false }
      $staged += $item
      $pwshArgs = "-NoLogo -NoExit -NoProfile -File `"$PSCommandPath`" -Runner $($s.Runner)"
      $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($tempLink)
      if ($wt) {
        $shortcut.TargetPath = $wt
        $shortcut.Arguments = "new-tab --title `"$($s.Name)`" --suppressApplicationTitle -d `"$repo`" `"$pwsh`" $pwshArgs"
      } else {
        $shortcut.TargetPath = $pwsh
        $shortcut.Arguments = $pwshArgs
      }
      $shortcut.WorkingDirectory = $repo
      $shortcut.Description = $s.Description
      $shortcut.IconLocation = "$icon,0"
      $shortcut.Save()
    }
    foreach ($item in $staged) {
      if (Test-Path -LiteralPath $item.Link) {
        [System.IO.File]::Copy($item.Link, $item.Backup, $true)
        $item.HadOriginal = $true
      }
      [System.IO.File]::Move($item.TempLink, $item.Link, $true)
      $item.Replaced = $true
    }
    foreach ($item in $staged) {
      if (Test-Path -LiteralPath $item.Backup) { Remove-Item -LiteralPath $item.Backup -Force -ErrorAction Ignore }
      Get-ChildItem -LiteralPath $ShortcutDir -File -ErrorAction Ignore |
        Where-Object { $_.Name -like ".$($item.Name).*.tmp.lnk" -or $_.Name -like "$($item.Name).lnk.*.bak" } |
        Remove-Item -Force -ErrorAction Ignore
      "shortcut written: $($item.Link)"
    }
  } catch {
    $errMsg = $_.Exception.Message
    foreach ($item in $staged) {
      $keepBackup = $false
      if ($item.Replaced) {
        if ($item.HadOriginal -and (Test-Path -LiteralPath $item.Backup)) {
          try {
            [System.IO.File]::Move($item.Backup, $item.Link, $true)
          } catch {
            $keepBackup = $true
            "shortcut rollback failed for $($item.Link): backup preserved at $($item.Backup) ($($_.Exception.Message))"
          }
        } else {
          Remove-Item -LiteralPath $item.Link -Force -ErrorAction Ignore
        }
      }
      if (Test-Path -LiteralPath $item.TempLink) { Remove-Item -LiteralPath $item.TempLink -Force -ErrorAction Ignore }
      if (-not $keepBackup -and (Test-Path -LiteralPath $item.Backup)) {
        Remove-Item -LiteralPath $item.Backup -Force -ErrorAction Ignore
      }
    }
    "shortcut install failed: $errMsg"
    exit 1
  }
  foreach ($link in $retired) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link; "shortcut removed: $link" }
  }
  exit 0
}

if (-not $Goal) {
  $Goal = (@'
Finish the Conclave-SDK implementation plan (todo/implementation-plan.md) 100% complete and aim for excellence: the best set of agent kits of its kind for Claude Code, Codex and Antigravity, better than what any large vendor would ship. Act autonomously under the Autonomy and ambition rules in AGENTS.md: decide and act instead of asking, heal what breaks at its owning layer, and improve the repo, its runners, tools and methods whenever they slow the work or let a defect through. Work it with the process-plan skill, as the prompt `process plan` does, without stopping between sections or phases. Never ask the operator a question: take the industry-standard option and record the decision, and what reversing it would cost, in the run file. The goal is met only when `python scripts/todo-graph.py query stats` shows verified equal to total, or every row still open is in phase 99 or waits on a Need this session cannot meet and the run file carries its PARKED line and park record.
'@).Trim()
}

# Who holds the run, read before anything starts. The guard's own field is session_id (scripts/campaign_guard.py).
$held = $null
if (Test-Path -LiteralPath $GuardFile) {
  $held = try { [string](Get-Content -LiteralPath $GuardFile -Raw | ConvertFrom-Json).session_id } catch { '' }
  if ($held -notmatch '^[0-9A-Za-z-]{8,64}$') { $held = '' }
}
if ($null -eq $held) {
  $Goal += ' No run guard was held when this session was launched: if process-plan finds a guard owned by another session, another run is live, so start nothing, never use --handover, and end the turn.'
} elseif ($held) {
  $Goal += " A run guard held by session $held was acknowledged by the operator at launch: take the run over from that session only, with ``acquire --handover resumed-from-launcher``. If the guard names any other session, another run is live: start nothing and end the turn."
} else {
  $Goal += ' A run guard file was present at launch but named no session: do not take it over. Report what the guard file holds and end the turn.'
}
# One line with no double quote: it is passed to the agent as a single argument. Claude Code allows 4,000 characters.
if ($Goal.Contains('"') -or $Goal.Contains("`n")) { 'the goal must be one line with no double quote'; exit 1 }
if ($Goal.Length -gt 4000) { "the goal is $($Goal.Length) characters; Claude Code allows 4,000"; exit 1 }

if ($Runner -eq 'agy') {
  if ([string]::IsNullOrEmpty($Model) -or $Model.IndexOf([char]0) -ge 0 -or $Model -match '\s') {
    "invalid agy model '$Model': must be a non-empty model ID with no whitespace or NUL"
    exit 1
  }
  if ($Model -cmatch '^gemini-pro-orchestrator($|-.+)$') {
    # Orchestrator models manage effort internally across phases and reject --effort.
  } elseif ($Model -cmatch '^.+-(low|medium|high|xhigh|max)$') {
    $modelEffort = $Matches[1]
    if ($Model -cmatch '^gemini-4-neon-' -and $modelEffort -cnotin @('low', 'medium', 'high', 'xhigh')) {
      "unsupported Neon effort '$modelEffort': gemini-4-neon supports low, medium, high, or xhigh (pass another -Model for max)"
      exit 1
    }
    if ($hasExplicitEffort -and $modelEffort -cne $effortLower) {
      "conflicting -Model '$Model' and -Effort '$Effort': Antigravity carries effort in the model name (expected -$effortLower)"
      exit 1
    }
  } else {
    "invalid agy model '$Model': non-Orchestrator agy models must end with -low, -medium, -high, -xhigh, or -max (or use gemini-pro-orchestrator)"
    exit 1
  }
  # Antigravity takes its flags as --name=value; --prompt-interactive runs the goal and keeps the session open. It
  # chooses its own conversation id, which the run guard records (agy --help, 1.5.6). Checked on agy 1.5.20: plain
  # models carry effort in the model name (-<effort>) and reject --effort, and Orchestrator manages effort internally.
  $agent = 'agy'
  $arguments = @("--model=$Model", '--dangerously-skip-permissions', "--prompt-interactive=$Goal")
} else {
  $agent = 'claude'
  $session = [guid]::NewGuid().ToString()
  $arguments = @('--session-id', $session, '--dangerously-skip-permissions', '--model', $Model, '--effort', $effortLower, '--name', $title, "/goal $Goal")
}
if ($DryRun) {
  "in $repo"
  if ($null -ne $held) { "a run guard is held by session $(if ($held) { $held } else { '(the guard file names none)' }): a real start asks before taking it over" }
  "$agent $($arguments[0..($arguments.Count - 2)] -join ' ') `"$($arguments[-1])`""
  exit 0
}

# Looked up, not assumed: a missing tool is named with its fix instead of failing as a bare "not recognized".
$python = (Get-Command python -CommandType Application -ErrorAction Ignore | Select-Object -First 1).Source
$stand_in = if ($agent -eq 'agy') { $AgyPath } else { $ClaudePath }
$program = if ($stand_in) { $stand_in } else { (Get-Command $agent -ErrorAction Ignore | Select-Object -First 1).Source }
if (-not $python) { 'python is not on PATH: install Python 3, then start again'; exit 1 }
if (-not $program) {
  if ($agent -eq 'agy') { 'agy is not on PATH: install Google Antigravity, then start again' } else { 'claude is not on PATH: install Claude Code, then start again' }
  exit 1
}

if ($null -ne $held) {
  "a run guard is held by session $(if ($held) { $held } else { '(the guard file names none)' })"
  'If that session is still working in another window, close this one now.'
  if (-not $TakeOver) { [void](Read-Host 'Press Enter to start a new session that takes the run over') }
}

# The sign-in (Claude Code's; Antigravity signs in itself). Each line says where it came from, never the token itself.
if ($agent -eq 'agy') {
  'sign-in: Antigravity uses its own Google sign-in'
} elseif ([Environment]::GetEnvironmentVariable($tokenName)) {
  'sign-in: the long-lived token this window already has'
} else {
  $token = if (Test-Path -LiteralPath $UserEnvKey) { (Get-Item -LiteralPath $UserEnvKey).GetValue($tokenName, $null) }
  if ($token) {
    [Environment]::SetEnvironmentVariable($tokenName, $token)
    $token = $null
    'sign-in: the long-lived token from your user variables'
  } else {
    'sign-in: no long-lived token is stored, so the session uses the claude.ai sign-in'
    "          to store one: run ``claude setup-token`` and keep its output as the user variable $tokenName"
  }
}

# claude.exe shows --name in its title; Antigravity emits terminal title sequences that overwrite the host title unless
# Windows Terminal locks the tab with --suppressApplicationTitle (which -InstallShortcut sets on wt.exe).
try { $Host.UI.RawUI.WindowTitle = $title } catch { Write-Verbose "window title not set: $($_.Exception.Message)" }
[Environment]::SetEnvironmentVariable('CONCLAVE_WRITER_MODEL', $Model)
Set-Location -LiteralPath $repo
& $program @arguments
