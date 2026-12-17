import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ProgressSummary, RecoveryView } from './RecoveryView'
import { monitoringLabel, validRecoveryReview } from './api/monitoring'
import type { ProgressReport, RecoveryReview } from './api/monitoring'
import type { Session } from './api/client'

const id='11111111-1111-4111-8111-111111111111'
const patient: Session={access_token:'synthetic',expires_at:Date.now()/1000+600,account:{account_id:'patient',role:'patient',assurance_level:'aal1',status:'active'}}
const doctor: Session={...patient,account:{account_id:'doctor',role:'doctor',assurance_level:'aal2',status:'active'}}
const progress: ProgressReport={contract:'ezcare.recovery-report.0.6.2.1',reported_status:'insufficient_information',clinical_recovery:'unknown',treatment_changes_enabled:false,uncertainty:'Missing answers never imply recovery or safety.',counts:{completed:1,declined:0,missed:2},timeline:[]}
const review: RecoveryReview={contract:'ezcare.private-monitoring-review.0.6.2.1',label:monitoringLabel,plan_id:id,source_sha256:'a'.repeat(64),assessment:{...progress,findings:[]},alerts:[{id,kind:'repeated_missed',revision:1,state:'pending',updated_at:'2026-12-17T10:00:00Z',finding:{reason:'Two synthetic check-ins were missed; status unknown.',uncertainty:'Not evidence of recovery.',support:[{job_id:id,due_at:1000,source_reference:'synthetic:scheduled-checkin:'+id}]}}],clinical_execution_enabled:false,external_notifications_enabled:false}
afterEach(()=>{cleanup();vi.unstubAllGlobals()})

it('shows patient-reported uncertainty without private clinical review',()=>{
  render(<ProgressSummary value={progress}/> )
  expect(screen.getByText(/Clinical recovery: unknown/)).toBeTruthy()
  expect(screen.queryByText(/SIMULATED DOCTOR ALERT/)).toBeNull()
})

it('never retrieves private assessments for a patient',()=>{
  const fetch=vi.fn();vi.stubGlobal('fetch',fetch)
  render(<RecoveryView session={patient} planId={id} caseId={id} end={vi.fn()}/> )
  expect(fetch).not.toHaveBeenCalled()
  expect(screen.queryByLabelText('Private simulated monitoring review')).toBeNull()
})

it('requires exact doctor confirmation and binds acknowledgement to source and alert revision',async()=>{
  const fetch=vi.fn().mockResolvedValueOnce(new Response(JSON.stringify(review),{status:200})).mockResolvedValueOnce(new Response(JSON.stringify({...review,alerts:[{...review.alerts[0],state:'acknowledged',revision:2}]}),{status:200}))
  vi.stubGlobal('fetch',fetch)
  render(<RecoveryView session={doctor} planId={id} caseId={id} end={vi.fn()}/> )
  const button=await screen.findByRole('button',{name:'Acknowledge simulated alert'}) as HTMLButtonElement
  expect(button.disabled).toBe(true)
  fireEvent.click(screen.getByRole('checkbox'));fireEvent.click(button)
  await screen.findByRole('button',{name:'Mark alert under review'})
  expect(JSON.parse(fetch.mock.calls[1]?.[1].body)).toMatchObject({alert_id:id,expected_revision:1,source_sha256:'a'.repeat(64),state:'acknowledged',confirmed:true})
})

it('uses explicit handoffs to existing case controls and rejects enabled real execution',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify(review),{status:200})))
  const listener=vi.fn();window.addEventListener('ezcare:monitoring-case-handoff',listener)
  render(<RecoveryView session={doctor} planId={id} caseId={id} end={vi.fn()}/> )
  fireEvent.click(await screen.findByRole('button',{name:'Prepare additional synthetic check-in request'}))
  expect((listener.mock.calls[0]?.[0] as CustomEvent).detail).toEqual({caseId:id,kind:'followup'})
  window.removeEventListener('ezcare:monitoring-case-handoff',listener)
  expect(validRecoveryReview({...review,clinical_execution_enabled:true} as unknown as RecoveryReview)).toBe(false)
})

it('hides a revoked case without treating case-scoped denial as global logout',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('{}',{status:403})))
  const end=vi.fn()
  render(<RecoveryView session={doctor} planId={id} caseId={id} end={end}/>)
  await screen.findByRole('alert')
  expect(end).not.toHaveBeenCalled()
  expect(screen.queryByText(/SIMULATED DOCTOR ALERT/)).toBeNull()
})
