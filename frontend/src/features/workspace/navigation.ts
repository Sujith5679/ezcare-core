import type { Role } from '../../api/session'
import type { IconName } from './WorkspaceIcon'

export type WorkspaceRoute = { path: string; label: string; icon: IconName }

export const roleTitle: Record<Role, string> = { patient: 'Patient dashboard', doctor: 'Clinical portal', admin: 'Administration', caregiver: 'Family care' }

const patient: WorkspaceRoute[] = [
  { path: '/workspace', label: 'Overview', icon: 'home' },
  { path: '/chat', label: 'AI Health Assistant', icon: 'sparkles' },
  { path: '/appointments', label: 'My Appointments', icon: 'calendar' },
  { path: '/medications', label: 'My Medications', icon: 'pill' },
  { path: '/reports', label: 'Medical Records', icon: 'folder' },
  { path: '/health-tracker', label: 'Health Tracker', icon: 'activity' },
  { path: '/care-plans', label: 'Care Plans & Follow-up', icon: 'calendar' },
  { path: '/discovery', label: 'Find Doctors & Hospitals', icon: 'pin' },
  { path: '/consultations', label: 'Messages', icon: 'message' },
  { path: '/family', label: 'Family Health', icon: 'users' },
  { path: '/profile', label: 'Settings', icon: 'settings' },
]

const doctor: WorkspaceRoute[] = [
  { path: '/workspace', label: 'Clinical Overview', icon: 'home' },
  { path: '/assignments', label: 'My Patients', icon: 'users' },
  { path: '/appointments', label: 'Appointments', icon: 'calendar' },
  { path: '/review', label: 'Clinical Review Queue', icon: 'clipboard' },
  { path: '/chat', label: 'AI Clinical Assistant', icon: 'sparkles' },
  { path: '/prescriptions', label: 'Prescriptions', icon: 'pill' },
  { path: '/patient-records', label: 'Medical Records', icon: 'folder' },
  { path: '/alerts', label: 'Patient Monitoring', icon: 'activity' },
  { path: '/consultations', label: 'Messages', icon: 'message' },
  { path: '/professional-profile', label: 'Settings', icon: 'settings' },
]

const admin: WorkspaceRoute[] = [
  { path: '/workspace', label: 'Admin Overview', icon: 'home' },
  { path: '/credentials', label: 'Credential Review', icon: 'clipboard' },
  { path: '/operations', label: 'Account Operations', icon: 'settings' },
]

const caregiver: WorkspaceRoute[] = [{ path: '/workspace', label: 'Authorized Profiles', icon: 'users' }]
export const workspaceNavigation: Record<Role, WorkspaceRoute[]> = { patient, doctor, admin, caregiver }

const extra: Partial<Record<Role, Record<string, string>>> = {
  patient: { '/medical-history': 'Medical history', '/report-viewer': 'Report viewer', '/assigned-doctor': 'My care team', '/consent': 'Privacy and consent', '/notifications': 'Notifications' },
  doctor: { '/notifications': 'Notifications' },
}

export function workspaceTitle(role: Role, path: string) {
  return workspaceNavigation[role].find(entry => entry.path === path)?.label
    ?? extra[role]?.[path] ?? (path === '/security' ? 'Account security' : undefined)
}
