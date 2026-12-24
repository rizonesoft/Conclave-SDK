import { expect, mock, test } from 'claude-code/testing'

import type { PaneData } from './types'

const PLAN_DATA: PaneData = {
  plan: { total: 224, verified: 192, withdrawn: 0, open: 32, percent: 86 },
  run: { active: true, phase: 0, session: '3f9280b0-8342', run_file: 'docs/phase-runs/2026-12-19-phase-0.md', run_id: '4de24b41c5cd', scope: 'plan' },
  section: { ref: 'D00 T05 §10', title: 'Seven-day post-rollout census', stamped: false, items_total: 4, items_done: 1 },
  review: { ref: 'D00 T05 §10', rounds_spent: 2, round_cap: 33, has_plan_review: true, has_completion: false, findings: { P1: 2, P2: 3, P3: 1 }, verdicts: ['fixed', 'clean'], last_verdict: 'clean', spiral: null, file: 'docs/reviews/00-reviewer/D00-T05-s10.md' },
  unattended: null,
  checked: '2026-12-19T01:57:14Z',
  errors: [],
}

const EMPTY_DATA: PaneData = {
  plan: null,
  run: null,
  section: null,
  review: null,
  unattended: null,
  checked: '2026-12-19T01:57:14Z',
  errors: ['conclave-pane.py not found'],
}

type On = Parameters<Parameters<typeof test>[1]>[1]

const stat = (kind: 'file' | 'dir' | 'other') => ({ value: { kind, size: 0, mtimeMs: 0, isLink: false, version: '1' } })

function setupMocks(on: On, response: PaneData) {
  on('command.register', () => ({ value: { command: 'conclave' } }))
  on('process.hookEnv', () => ({ value: {} }))
  on('fs.stat', (_, e) => stat(e.path.endsWith('/.conclave') ? 'dir' : 'file'))
  on('fs.read', () => ({ value: '{}' }))
  on('ui.panes', () => ({ value: [] }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('clock.every', () => ({ value: { id: 'test-timer' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('process.run', () => ({
    value: { exitCode: 0, stdout: JSON.stringify(response), stderr: '', isStdoutTruncated: false, isStderrTruncated: false },
  }))
}

const PANE = { component: 'Pane', plugin: 'conclave', requestId: 'conclave', props: {} } as const

for (const surface of ['terminal', 'desktop'] as const) {
  test(`renders plan progress on ${surface}`, async ($, on) => {
    setupMocks(on, PLAN_DATA)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })
    await $.command.run({ command: 'conclave', args: '' })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /192 of 224/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /86%/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /32 open, 0 withdrawn$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /^Checked \d+:\d\d:\d\d/ })).toBeDefined()
    await ui.unmount()
  })

  test(`renders active run on ${surface}`, async ($, on) => {
    setupMocks(on, PLAN_DATA)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })
    await $.command.run({ command: 'conclave', args: '' })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /Phase 0/ })).toBeDefined()
    await ui.unmount()
  })

  test(`renders review findings on ${surface}`, async ($, on) => {
    setupMocks(on, PLAN_DATA)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })
    await $.command.run({ command: 'conclave', args: '' })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /2 rounds/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /2 P1/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /3 P2/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /clean/ })).toBeDefined()
    await ui.unmount()
  })

  test(`shows errors when present on ${surface}`, async ($, on) => {
    setupMocks(on, EMPTY_DATA)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })
    await $.command.run({ command: 'conclave', args: '' })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /Plan data not available/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /conclave-pane\.py not found/ })).toBeDefined()
    await ui.unmount()
  })

  test(`shows spiral warning on ${surface}`, async ($, on) => {
    const spiralData: PaneData = {
      ...PLAN_DATA,
      review: { ...PLAN_DATA.review!, spiral: 'Recurring finding: correctness in rounds 1 and 3' },
    }
    setupMocks(on, spiralData)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })
    await $.command.run({ command: 'conclave', args: '' })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /Spiral:/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /Recurring finding/ })).toBeDefined()
    await ui.unmount()
  })

  test(`does nothing in headless on ${surface}`, async ($, on) => {
    let processRan = false
    on('command.register', () => ({ value: { command: 'conclave' } }))
    on('process.hookEnv', () => ({ value: {} }))
    on('fs.stat', (_, e) => stat(e.path.endsWith('/.conclave') ? 'dir' : 'file'))
  on('fs.read', () => ({ value: '{}' }))
    on('ui.panes', () => ({ value: [] }))
    on('ui.open', () => ({ value: { isPlaced: true } }))
    on('clock.every', () => ({ value: { id: 'test-timer' } }))
    on('session.start', (_, e) => ({ cwd: e.cwd }))
    on('process.run', () => {
      processRan = true
      return { value: { exitCode: 0, stdout: '{}', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
    })
    await $.session.start({ cwd: '/tmp/test', surface: null, isInteractive: false })
    expect(processRan).toBe(false)
  })

  test(`shows unattended run on ${surface}`, async ($, on) => {
    const withUnattended: PaneData = {
      ...PLAN_DATA,
      unattended: { active: true, writer: 'claude', writer_model: 'claude-opus-4-6', started: '2026-12-19T01:00:00Z' },
    }
    setupMocks(on, withUnattended)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })
    await $.command.run({ command: 'conclave', args: '' })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /Unattended run/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /claude/ })).toBeDefined()
    await ui.unmount()
  })

  test(`shows trouble when script exits non-zero on ${surface}`, async ($, on) => {
    on('command.register', () => ({ value: { command: 'conclave' } }))
    on('process.hookEnv', () => ({ value: {} }))
    on('fs.stat', (_, e) => stat(e.path.endsWith('/.conclave') ? 'dir' : 'file'))
  on('fs.read', () => ({ value: '{}' }))
    on('ui.panes', () => ({ value: [] }))
    on('ui.open', () => ({ value: { isPlaced: true } }))
    on('clock.every', () => ({ value: { id: 'test-timer' } }))
    on('session.start', (_, e) => ({ cwd: e.cwd }))
    on('process.run', () => ({
      value: { exitCode: 1, stdout: '', stderr: 'FileNotFoundError', isStdoutTruncated: false, isStderrTruncated: false },
    }))
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })
    await $.command.run({ command: 'conclave', args: '' })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /FileNotFoundError/ })).toBeDefined()
    await ui.unmount()
  })
}

const PLAN = 'todo/implementation-plan.md'
const PROJECT: Record<string, string> = { '.conclave': 'dir', [PLAN]: '# Plan' }
const NAMED = '{"layout": {"plan": "docs/plan.md"}}'

// What the mod asks of the engine, counted.
function counted(on: On, has: { files?: Record<string, string>; env?: Record<string, string>; panes?: { id: string }[] } = {}) {
  const seen = { commands: 0, opens: 0, reads: 0, envs: 0, cwd: '' as string | undefined, argv: [] as readonly string[], panes: has.panes ?? [] }
  const clock = mock.clock(on)
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('process.hookEnv', () => { seen.envs++; return { value: has.env ?? {} } })
  const files = has.files ?? PROJECT // 'dir' for a folder, otherwise the file's text
  const at = (path: string) => files[path.replace('/tmp/test/', '')]
  on('fs.stat', (_, e) => {
    const found = at(e.path)
    if (found === undefined) throw new Error('ENOENT')
    return stat(found === 'dir' ? 'dir' : 'file')
  })
  on('fs.read', (_, e) => ({ value: at(e.path) ?? '' }))
  on('ui.panes', () => ({ value: seen.panes as never }))
  on('ui.close', () => ({ value: undefined }))
  on('command.register', () => { seen.commands++; return { value: { command: 'conclave' } } })
  on('ui.open', () => { seen.opens++; seen.panes = [{ id: 'conclave' }]; return { value: { isPlaced: true } } })
  on('process.run', (_, e) => {
    seen.reads++
    seen.cwd = e.init?.cwd
    seen.argv = e.argv
    return { value: { exitCode: 0, stdout: JSON.stringify(PLAN_DATA), stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  return { seen, clock }
}
const WINDOW = { cwd: '/tmp/test', surface: 'terminal', isInteractive: true } as const

const OUTSIDE: [string, Record<string, string>][] = [
  ['an empty folder', {}],
  ['.conclave and no plan', { '.conclave': 'dir' }],
  ['a plan and no .conclave', { [PLAN]: '# Plan' }],
  ['a file named .conclave', { '.conclave': 'text', [PLAN]: '# Plan' }],
  ['a plan.json whose plan is not there', { '.conclave': 'dir', 'todo/plan.json': NAMED, [PLAN]: '# Plan' }],
]
for (const [name, files] of OUTSIDE) {
  test(`does nothing with ${name}`, async ($, on) => {
    const { seen, clock } = counted(on, { files })
    await $.session.start(WINDOW)
    await clock.advance(180_000)
    expect([seen.commands, seen.opens, seen.reads, seen.envs]).toEqual([0, 0, 0, 0])
  })
}

const INSIDE: [string, Record<string, string>][] = [
  ['the usual place', PROJECT],
  ['the place plan.json names', { '.conclave': 'dir', 'todo/plan.json': NAMED, 'docs/plan.md': '# Plan' }],
  ['the usual place, plan.json unreadable', { ...PROJECT, 'todo/plan.json': '{' }],
]
for (const [name, files] of INSIDE) {
  test(`a Conclave project has /conclave, read by the mod's own script: plan in ${name}`, async ($, on) => {
    const { seen } = counted(on, { files })
    await $.session.start(WINDOW)
    await $.command.run({ command: 'conclave', args: '' })
    expect([seen.commands, seen.reads, seen.cwd]).toEqual([1, 1, '/tmp/test'])
    expect(seen.argv[1]).toMatch(/conclave\/conclave-pane\.py$/)
  })
}

test("leaves another mod's /conclave alone outside a Conclave project", async ($, on) => {
  const { seen } = counted(on, { files: {} })
  on('command.run', () => ({ text: 'theirs' }))
  await $.session.start(WINDOW)
  const ran = await $.command.run({ command: 'conclave', args: '' })
  expect(ran).toEqual({ text: 'theirs' })
  expect([seen.opens, seen.reads]).toEqual([0, 0])
})

test('stops reading when the pane is gone without a close', async ($, on) => {
  const { seen, clock } = counted(on)
  await $.session.start(WINDOW)
  await $.command.run({ command: 'conclave', args: '' })
  seen.panes = []
  await clock.advance(180_000)
  expect(seen.reads).toBe(1)
})

test('does nothing in a terminal window nobody attends', async ($, on) => {
  const { seen, clock } = counted(on, { env: { CLAUDE_CODE_SESSION_ATTENDED: '0' } })
  await $.session.start(WINDOW)
  await clock.advance(180_000)
  expect([seen.commands, seen.opens, seen.reads]).toEqual([0, 0, 0])
})

test('opens and reads nothing until /conclave', async ($, on) => {
  const { seen, clock } = counted(on)
  await $.session.start(WINDOW)
  await clock.advance(180_000)
  expect([seen.commands, seen.opens, seen.reads]).toEqual([1, 0, 0])
})

// A test's `$` cannot close a pane, so a second plugin's command does.
const CLOSER = {
  name: 'closer',
  register: (on: On) => {
    on('command.run', { command: 'close-pane' }, async $ => {
      await $.ui.close({ id: 'conclave' })
      return { text: 'closed' }
    })
  },
}

test('reads the project while the pane is open and stops when it closes', { plugins: [CLOSER] }, async ($, on) => {
  const { seen, clock } = counted(on)
  await $.session.start(WINDOW)
  await $.command.run({ command: 'conclave', args: '' })
  expect([seen.opens, seen.reads, seen.cwd]).toEqual([1, 1, '/tmp/test'])
  await clock.advance(60_000)
  expect(seen.reads).toBe(2)
  await $.command.run({ command: 'close-pane', args: '' })
  await clock.advance(180_000)
  expect(seen.reads).toBe(2)
})

test('a reload keeps reading for a pane left open', async ($, on) => {
  const { seen, clock } = counted(on, { panes: [{ id: 'conclave' }] })
  await $.session.start(WINDOW)
  await clock.settle()
  expect([seen.opens, seen.reads]).toEqual([0, 1])
})
