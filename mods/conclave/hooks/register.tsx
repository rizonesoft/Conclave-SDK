import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, Timer } from 'claude-code'

import type { PaneData } from '../types'

const PANE = 'conclave'
const REFRESH = 60_000
const SCRIPT = 'conclave-pane.py' // ships with the mod and reads the project it is run in

const data = atom({ plugin: 'conclave', key: 'data' } as const, null, { shape: 'data-1' })
const trouble = atom({ plugin: 'conclave', key: 'trouble' } as const, '', { shape: 'trouble-1' })

// This window's state, the module's own: a reload starts it over, and session.start reads the pane back.
const win = {
  root: '', // the project's folder, set only in a person's window on a Conclave project
  paneUp: false,
  timer: undefined as Timer | undefined,
}

async function refresh($: EngineInterface) {
  try {
    const ran = await $.process.run(['python', `${$.plugin.root}/${SCRIPT}`], { cwd: win.root, timeoutMs: 10_000 })
    if (ran.exitCode !== 0) {
      const msg = ran.stderr.trim().slice(0, 200) || `exit ${ran.exitCode}`
      await update($, trouble, () => `conclave-pane.py: ${msg}`)
      return
    }
    const now = JSON.parse(ran.stdout) as PaneData
    await update($, data, () => now)
    await update($, trouble, () => '')
  } catch (error) {
    await update($, trouble, () => `Cannot refresh: ${String(error).slice(0, 200)}`)
  }
}

// The engine can drop a pane without this mod's ui.close (a drawing that throws), so each turn of the timer looks first.
async function tick($: EngineInterface) {
  const open = await $.ui.panes().catch(() => [])
  if (open.some(pane => pane.id === PANE)) return refresh($)
  win.paneUp = false
  stop()
}

// Reads now and every REFRESH while the pane is open; resolves once the first read has landed.
async function start($: EngineInterface) {
  if (!win.root || !win.paneUp || win.timer) return
  win.timer = $.clock.every(REFRESH, () => void tick($))
  await refresh($)
}

// A Conclave project has a .conclave folder and a plan, where todo/plan.json says or in its usual place (as conclave-pane.py).
async function isProject($: EngineInterface, cwd: string) {
  const is = async (path: string, kind: 'file' | 'dir') =>
    (await $.fs.stat(`${cwd}/${path}`).catch(() => undefined))?.kind === kind
  if (!(await is('.conclave', 'dir'))) return false
  let plan = 'todo/implementation-plan.md'
  if (await is('todo/plan.json', 'file')) {
    try {
      const named = JSON.parse(await $.fs.read(`${cwd}/todo/plan.json`))?.layout?.plan
      if (typeof named === 'string' && named) plan = named
    } catch {} // the script says that the file is unreadable, and reads the usual place too
  }
  return is(plan, 'file')
}

function stop() {
  win.timer?.cancel()
  win.timer = undefined
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    // A person's window only, and only in a Conclave project. Attendance that can't be read counts as nobody.
    if (!e.isInteractive || e.surface === null) return started
    if (!(await isProject($, e.cwd))) return started
    const env = await $.process.hookEnv().catch(() => undefined)
    if (!env || env.CLAUDE_CODE_SESSION_ATTENDED === '0') return started
    win.root = e.cwd
    await $.command.register({ name: 'conclave', description: 'Show plan and review progress' })
    // A reload keeps a pane the person had open.
    win.paneUp = (await $.ui.panes()).some(pane => pane.id === PANE)
    void start($)
    return started
  })

  on('command.run', { command: 'conclave' }, async ($, e, next) => {
    if (!win.root) return next(e)
    const opened = await $.ui.open({ id: PANE, title: 'Conclave' })
    // A pane still waiting for room reads nothing: its first drawing starts the reads (ui.render below).
    win.paneUp = opened.isPlaced
    await start($)
    return { text: opened.isPlaced ? 'Conclave pane opened.' : `Conclave pane waits for room: ${opened.reason}` }
  })

  on('ui.close', async ($, e, next) => {
    const closed = await next(e)
    if (e.id !== PANE) return closed
    win.paneUp = false
    stop()
    return closed
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Progress } = $.ui.resolve(e)
    if (win.root && !win.paneUp) {
      win.paneUp = true
      void start($)
    }
    const now = await read($, data)
    const bad = await read($, trouble)

    if (!now) {
      return (
        <Box flexDirection="column">
          <Text dimColor>{bad || 'Reading Conclave...'}</Text>
        </Box>
      )
    }

    const errors = now.errors.length > 0
    const plan = now.plan
    const run = now.run
    const section = now.section
    const review = now.review
    const unattended = now.unattended

    return (
      <Box flexDirection="column" gap={1}>
        {bad !== '' && <Text color="error">{bad}</Text>}

        {plan && (
          <Box flexDirection="column">
            <Text bold color="suggestion">Plan progress</Text>
            <Progress
              label={`${plan.verified} of ${plan.total} verified`}
              value={plan.verified + plan.withdrawn}
              max={plan.total}
              valueText={`${plan.percent}%`}
              color={plan.percent >= 90 ? 'success' : plan.percent >= 50 ? 'warning' : 'error'}
            />
            <Text dimColor>
              {plan.open} open, {plan.withdrawn} withdrawn
            </Text>
          </Box>
        )}
        {!plan && <Text color="error">Plan data not available</Text>}

        {run && (
          <Box flexDirection="column">
            <Text bold color="suggestion">Active run</Text>
            <Text>
              Phase {String(run.phase ?? '?')}, {run.scope} scope
            </Text>
            <Text dimColor>
              Session {run.session}, run {run.run_id.slice(0, 8)}
            </Text>
          </Box>
        )}
        {!run && <Text dimColor>No active campaign run</Text>}

        {section && (
          <Box flexDirection="column">
            <Text bold color="suggestion">Current section</Text>
            <Text>{section.ref}: {section.title}</Text>
            {section.items_total != null && (
              <Progress
                label="Checklist"
                value={section.items_done ?? 0}
                max={section.items_total}
                valueText={`${section.items_done ?? 0}/${section.items_total}`}
                color={section.items_done === section.items_total ? 'success' : 'warning'}
              />
            )}
          </Box>
        )}

        {review && (
          <Box flexDirection="column">
            <Text bold color={review.spiral ? 'error' : 'suggestion'}>Review</Text>
            <Text>
              {plural(review.rounds_spent, 'round')} used
              {review.round_cap != null && ` of ${review.round_cap}`}
            </Text>
            {(review.findings.P1 > 0 || review.findings.P2 > 0 || review.findings.P3 > 0) && (
              <Text>
                Findings:
                {review.findings.P1 > 0 && <Text color="error"> {review.findings.P1} P1</Text>}
                {review.findings.P2 > 0 && <Text color="warning"> {review.findings.P2} P2</Text>}
                {review.findings.P3 > 0 && <Text dimColor> {review.findings.P3} P3</Text>}
              </Text>
            )}
            {review.last_verdict && (
              <Text dimColor>Last verdict: {review.last_verdict}</Text>
            )}
            {review.has_plan_review && <Text dimColor>Plan review: done</Text>}
            {review.has_completion && <Text dimColor>Completion review: done</Text>}
            {review.spiral && (
              <Text color="error">Spiral: {review.spiral}</Text>
            )}
          </Box>
        )}

        {unattended && (
          <Box flexDirection="column">
            <Text bold color="warning">Unattended run</Text>
            <Text>
              Writer: {unattended.writer}
              {unattended.writer_model && ` (${unattended.writer_model})`}
            </Text>
            {unattended.started && <Text dimColor>Started: {unattended.started}</Text>}
          </Box>
        )}

        {errors && (
          <Box flexDirection="column">
            <Text color="error">Errors</Text>
            {now.errors.map((err, i) => <Text color="error" key={`err-${i}`}>{err}</Text>)}
          </Box>
        )}

        <Text dimColor>Checked {now.checked ? new Date(now.checked).toLocaleTimeString() : 'not yet'}</Text>
      </Box>
    )
  })
}
