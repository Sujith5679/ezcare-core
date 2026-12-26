import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { DiscoveryAnswer, DiscoveryControls } from './DiscoveryView'
import type { DiscoveryResult } from './api/client'
import { validDiscovery } from './api/client'

const result: DiscoveryResult = { contract: 'ezcare.discovery.0.5.1.1', status: 'completed', mode: 'offline_synthetic', message: 'Synthetic public options', search_id: 'search', preferences: { place: 'delhi', kinds: ['hospital'], radius_km: 3 }, expires_at: Math.floor(Date.now() / 1000) + 300, result_sha256: 'a'.repeat(64), missing: [], notices: ['OFFLINE SYNTHETIC RESULTS'], excluded_count: 0, manual_sources: ['https://hfr.abdm.gov.in/'], booking_enabled: false, clinical_use_enabled: false, handoff: null,
  cards: [{ listing: { id: 'fixture:hospital', aliases: [], kind: 'hospital', name: 'SYNTHETIC Hospital', address: 'SYNTHETIC Address', latitude: 28.63, longitude: 77.21, phone: null, website: null, specialties: [], languages: [], consultation_fee_inr: null, wheelchair: null, credentials: null, ratings: null, appointment_availability: null, sources: [{ id: 'source', url: 'https://example.test/discovery', license_url: 'https://creativecommons.org/publicdomain/zero/1.0/', retrieved_at: Math.floor(Date.now() / 1000), attribution: 'EzCare synthetic fixture', license: 'CC0', origin: 'synthetic', source_updated_at: null }], field_sources: { name: ['source'] }, conflicts: [], uncertainty: ['Not a real provider'] }, distance_km: 1, reasons: ['Approximate straight-line distance; no clinical recommendation.'], unknown: ['consultation fee', 'credentials', 'appointment availability'], preferred: false, directions_url: 'https://www.openstreetmap.org/directions?to=28.63%2C77.21' }] }
afterEach(() => cleanup())

it('submits explicit public search preferences with live access off by default', () => {
  const send = vi.fn()
  render(<DiscoveryControls disabled={false} send={send} />)
  fireEvent.change(screen.getByRole('combobox', { name: 'Public search location' }), { target: { value: 'delhi' } })
  fireEvent.change(screen.getByRole('spinbutton', { name: 'Discovery budget INR' }), { target: { value: '500' } })
  fireEvent.click(screen.getByRole('button', { name: 'Search with these preferences' }))
  expect(send).toHaveBeenCalledOnce()
  expect(send.mock.calls[0]?.[0]).toMatchObject({ action: 'search', preferences: { place: 'delhi', radius_km: 3, kinds: ['hospital'], budget_inr: 500, live: false } })
  expect(send.mock.calls[0]?.[0]).not.toHaveProperty('patient_id')
})

it('shows synthetic sources and unknowns and binds explicit selection to the result hash', () => {
  const select = vi.fn()
  render(<DiscoveryAnswer value={result} disabled={false} select={select} />)
  expect(screen.getByRole('heading', { name: 'Simulated listings' })).toBeTruthy()
  expect(screen.getByText(/Consultation fee: Unknown/)).toBeTruthy()
  expect(screen.getByRole('link', { name: 'EzCare synthetic fixture' }).getAttribute('referrerpolicy')).toBe('no-referrer')
  fireEvent.click(screen.getByRole('button', { name: 'Select preferred option 1' }))
  expect(select.mock.calls[0]?.[0]).toEqual({ action: 'select', search_id: 'search', listing_id: 'fixture:hospital', result_sha256: 'a'.repeat(64), confirmed: true })
  expect(screen.queryByRole('button', { name: /book appointment/i })).toBeNull()
})

it('disables expired selection and rejects unsafe links or enabled booking contracts', () => {
  render(<DiscoveryAnswer value={{ ...result, expires_at: 1 }} disabled={false} select={vi.fn()} />)
  expect((screen.getByRole('button', { name: 'Select preferred option 1' }) as HTMLButtonElement).disabled).toBe(true)
  expect(validDiscovery(result)).toBe(true)
  expect(validDiscovery({ ...result, booking_enabled: true } as unknown as DiscoveryResult)).toBe(false)
  expect(validDiscovery({ ...result, cards: [{ ...result.cards[0]!, directions_url: 'javascript:alert(1)' }] })).toBe(false)
})
