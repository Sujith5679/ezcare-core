// Offline escalation floor; no model, server, identity or storage is needed.
export type SafetySignal = { rule_id: string; reason: string; matched_text: string; evidence_url: string }
export type EmergencyScreen = { urgent: boolean; message: string | null; signals: SafetySignal[]; clinical_use_enabled: false }
export const emergencyGuidance = 'If this is happening now, call 112 in India or your local emergency number elsewhere. Do not wait for a chat reply. EzCare cannot contact emergency services for you.'
const urgent = /\b(?:(?:can't|cannot|can not|unable to) breathe|(?:not|stopped) breathing|(?:trouble|difficulty) breathing|shortness of breath|struggling (?:to|for) breath(?:e)?|chest (?:pain|pressure|tightness|hurts|aching)|pain in (?:my|the|their) chest|unconscious|unresponsive|(?:heavy|severe|uncontrolled) bleeding|bleeding (?:heavily|won't stop)|face droop(?:ing)?|slurred speech|sudden one.sided (?:weakness|numbness)|sudden (?:arm|leg|facial) weakness|cannot (?:raise|lift) (?:my |one |the )?arm|(?:throat|tongue|lips?) (?:is |are )?(?:suddenly )?sw(?:ollen|elling)|swelling (?:of|in) (?:my |the )?(?:throat|tongue)|throat (?:is )?closing|(?:having|ongoing) (?:a )?seizure|overdose|choking)\b/gi
export function localEmergency(text: string, symptoms = '', location = ''): EmergencyScreen {
  const value = text.normalize('NFKC').replaceAll('’', "'")
  const signals: SafetySignal[] = []
  for (const match of value.matchAll(urgent)) {
    const prefix = value.slice(0, match.index).split(/[.;\n]|\bbut\b/i).at(-1) ?? ''
    if (!/^(?:not breathing|stopped breathing)/i.test(match[0]) && /(?:\bno|\bdenies|\bwithout|\bdo not have|\bdon't have|\bdoes not have|\bdoesn't have)\s+(?:any\s+)?$/i.test(prefix)) continue
    signals.push({ rule_id: 'offline_warning', reason: 'A deterministic warning sign was detected. Do not wait for further questions.', matched_text: match[0], evidence_url: 'https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/' })
    if (signals.length >= 12) break
  }
  if (!signals.length && /\bpain\b/i.test(symptoms) && !/\b(?:no|denies|without)\s+pain\b/i.test(symptoms) && /\bchest\b/i.test(location) && !/\b(?:not|no|without)\s+(?:in\s+)?(?:my\s+|the\s+)?chest\b/i.test(location)) {
    signals.push({ rule_id: 'combined_chest_warning', reason: 'Reported current pain and a chest location form a warning across intake turns.', matched_text: location, evidence_url: 'https://www.nhs.uk/conditions/heart-attack/symptoms/' })
  }
  return { urgent: signals.length > 0, message: signals.length ? emergencyGuidance : null, signals, clinical_use_enabled: false }
}
