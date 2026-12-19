export type PlanStats = {
  total: number
  verified: number
  withdrawn: number
  open: number
  percent: number
}

export type RunInfo = {
  active: boolean
  phase: number | null
  session: string
  run_file: string
  run_id: string
  scope: string
}

export type SectionInfo = {
  ref: string
  title: string
  stamped: boolean
  items_total?: number
  items_done?: number
}

export type ReviewInfo = {
  ref: string
  rounds_spent: number
  round_cap: number | null
  has_plan_review: boolean
  has_completion: boolean
  findings: { P1: number; P2: number; P3: number }
  verdicts: string[]
  last_verdict: string | null
  spiral: string | null
  file: string
}

export type UnattendedInfo = {
  active: boolean
  writer: string
  writer_model: string
  started: string
}

export type PaneData = {
  plan: PlanStats | null
  run: RunInfo | null
  section: SectionInfo | null
  review: ReviewInfo | null
  unattended: UnattendedInfo | null
  checked: string | null
  errors: string[]
}

declare module 'claude-code' {
  interface PluginState {
    conclave: {
      data: Shaped<PaneData | null>
      trouble: Shaped<string>
    }
  }
}
