import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { Family } from './Family'
import type { Session } from './api/client'
import { emergencyGuidance } from './safety'

const session: Session = { access_token: 'fictional', expires_at: Date.now()/1000+600, account: { account_id:'patient',role:'patient',status:'active',assurance_level:'aal1' },family_enabled:true,family_context:'context-a' }
const state = { actor_id:'patient',role:'patient', active:{ profile_id:'a',revision:0,context:'context-a' }, profiles:[{ id:'a',label:'SYNTHETIC Alpha',kind:'self',consented:true,revision:1,owned:true },{ id:'b',label:'SYNTHETIC Beta',kind:'dependent',consented:true,revision:1,owned:true }], grants:[],guardians:[] }
const workspace = { profile_id:'a',context:'context-a',appointments:[],plans:[],records:[{id:'fact',wording:'SYNTHETIC PRIVATE A',origin:'patient_reported',verification:'unverified'}],contacts:[],notifications:[] }
const response = (v: object) => new Response(JSON.stringify(v),{status:200})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('clears previous profile content while a switch is pending and sends exact selection revision', async () => {
  let resolve: (r: Response) => void = () => {}
  const fetch = vi.fn().mockImplementation((url: URL) => String(url).endsWith('/select') ? new Promise<Response>(r => {resolve=r}) : Promise.resolve(response(String(url).endsWith('/state') ? state : workspace)))
  vi.stubGlobal('fetch', fetch)
  const changed=vi.fn()
  render(<Family session={session} changed={changed}><p>PRIVATE CHAT A</p></Family>)
  fireEvent.click(await screen.findByText('Manage family profiles, consent & caregiver access'))
  await screen.findByText(/SYNTHETIC PRIVATE A/)
  fireEvent.change(screen.getByLabelText('Active fictional profile'),{target:{value:'b'}})
  expect(screen.queryByText(/SYNTHETIC PRIVATE A/)).toBeNull()
  expect(screen.queryByText('PRIVATE CHAT A')).toBeNull()
  const call=fetch.mock.calls.find(c=>String(c[0]).endsWith('/select'))!
  expect(JSON.parse(call[1].body)).toEqual({profile_id:'b',expected_revision:0,confirmed:true})
  expect(call[1].headers.get('X-EzCare-Profile-Context')).toBe('context-a')
  resolve(response({...state,active:{profile_id:'b',revision:1,context:'context-b'}}))
  await waitFor(()=>expect(changed).toHaveBeenCalledWith(expect.objectContaining({family_context:'context-b'})))
})

it('shows emergency guidance immediately during API outage and does not claim dispatch', async () => {
  const fetch=vi.fn().mockImplementation((url: URL)=>String(url).endsWith('/emergency') ? Promise.reject(new Error('offline')) : Promise.resolve(response(String(url).endsWith('/state') ? state : workspace)))
  vi.stubGlobal('fetch',fetch)
  render(<Family session={session} changed={vi.fn()}><p>PRIVATE CHAT A</p></Family>)
  fireEvent.click(await screen.findByText('Manage family profiles, consent & caregiver access'))
  await screen.findByText(/SYNTHETIC PRIVATE A/)
  fireEvent(window, new CustomEvent('ezcare:case-emergency', { detail: 'I cannot breathe' }))
  expect(screen.getByText(emergencyGuidance)).toBeTruthy()
  expect(screen.queryByText('PRIVATE CHAT A')).toBeNull()
  await screen.findByText('Notification was not confirmed. Emergency guidance remains available.')
})

it('caregiver sees only explicitly granted patient-safe information and clears it on revoked refresh',async()=>{
  const caregiver={...session, account:{...session.account,account_id:'caregiver',role:'caregiver' as const}}
  const safe={...workspace,records:[],appointments:[{id:'appointment',provider_name:'SYNTHETIC Clinic',slot:'2099-01-01',state:'booked',label:'SIMULATED'}]}
  let revoked=false
  vi.stubGlobal('fetch',vi.fn().mockImplementation((url: URL)=>Promise.resolve(response(String(url).endsWith('/state') ? {...state,role:'caregiver',active:revoked?null:state.active,profiles:revoked?[]:state.profiles.slice(0,1)} : safe))))
  const changed=vi.fn()
  render(<Family session={caregiver} changed={changed}><p>APP HELP</p></Family>)
  await screen.findByText(/SYNTHETIC Clinic/)
  expect(screen.queryByLabelText('Fictional family note')).toBeNull()
  expect(screen.queryByText('Clinical review')).toBeNull()
  revoked=true;fireEvent.click(screen.getByText('Refresh family access'))
  await waitFor(()=>expect(changed).toHaveBeenCalledWith(expect.objectContaining({family_context:null})))
  expect(screen.queryByText(/SYNTHETIC Clinic/)).toBeNull()
})

it('shows an empty caregiver workspace without granting profile or chat access', async () => {
  const caregiver = { ...session, account: { ...session.account, role: 'caregiver' as const } }
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ ...state, role: 'caregiver', active: null, profiles: [] })))
  render(<Family session={caregiver} changed={vi.fn()}><p>PRIVATE DEPENDENT CHAT</p></Family>)
  expect(screen.getByRole('heading', { name: 'Caregiver workspace' })).toBeTruthy()
  await screen.findByText(/Without a current grant/)
  expect(screen.queryByText('PRIVATE DEPENDENT CHAT')).toBeNull()
})
