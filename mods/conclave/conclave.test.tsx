import { expect, test } from 'claude-code/testing'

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

function setupMocks(on: On, response: PaneData) {
  on('command.register', () => ({ value: { command: 'conclave' } }))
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

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /192 of 224/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /86%/ })).toBeDefined()
    await ui.unmount()
  })

  test(`renders active run on ${surface}`, async ($, on) => {
    setupMocks(on, PLAN_DATA)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /Phase 0/ })).toBeDefined()
    await ui.unmount()
  })

  test(`renders review findings on ${surface}`, async ($, on) => {
    setupMocks(on, PLAN_DATA)
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })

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

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /Spiral:/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /Recurring finding/ })).toBeDefined()
    await ui.unmount()
  })

  test(`does nothing in headless on ${surface}`, async ($, on) => {
    let processRan = false
    on('command.register', () => ({ value: { command: 'conclave' } }))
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

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /Unattended run/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /claude/ })).toBeDefined()
    await ui.unmount()
  })

  test(`shows trouble when script exits non-zero on ${surface}`, async ($, on) => {
    on('command.register', () => ({ value: { command: 'conclave' } }))
    on('ui.open', () => ({ value: { isPlaced: true } }))
    on('clock.every', () => ({ value: { id: 'test-timer' } }))
    on('session.start', (_, e) => ({ cwd: e.cwd }))
    on('process.run', () => ({
      value: { exitCode: 1, stdout: '', stderr: 'FileNotFoundError', isStdoutTruncated: false, isStderrTruncated: false },
    }))
    await $.session.start({ cwd: '/tmp/test', surface, isInteractive: true })

    const ui = await $.ui.mount({ ...PANE, surface })
    expect(await ui.find({ type: 'Text', text: /FileNotFoundError/ })).toBeDefined()
    await ui.unmount()
  })
}
