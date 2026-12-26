// Session contracts shared by feature clients; no runtime state is retained here.
export type Role = 'patient' | 'doctor' | 'admin' | 'caregiver'
export type Account = {
  account_id: string
  role: Role
  status: 'active'
  assurance_level: 'aal1' | 'aal2'
}
export type Session = { password_auth?: boolean; test_workflows?: boolean; product_mode?: boolean; product_preview?: boolean; education_enabled?: boolean; operational_admin_enabled?: boolean; retained_sources_enabled?: boolean; access_token: string; expires_at: number; account: Account; care_enabled?: boolean; appointments_enabled?: boolean; monitoring_enabled?: boolean; family_enabled?: boolean; family_context?: string | null; family_revision?: number; family_storage_allowed?: boolean }
