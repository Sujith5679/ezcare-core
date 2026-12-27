export const entryKinds = ['measurement', 'journal', 'reminder', 'adherence', 'conversation', 'preference'] as const
export type EntryKind = typeof entryKinds[number]
export type Entry = { id: string; kind: EntryKind; title: string; value: string; at: string; note: string }
export type Ledger = { consent: boolean; entries: Entry[] }

const name = 'ezcare-guest-v1'
const key = 'ledger'
export const emptyLedger: Ledger = { consent: false, entries: [] }

function open() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(name, 1)
    request.onupgradeneeded = () => request.result.createObjectStore('local')
    request.onerror = () => reject(request.error)
    request.onsuccess = () => resolve(request.result)
    request.onblocked = () => reject(new Error('Guest storage is blocked'))
  })
}

export async function loadLedger(): Promise<Ledger> {
  const db = await open()
  try {
    return await new Promise<Ledger>((resolve, reject) => {
      const request = db.transaction('local').objectStore('local').get(key)
      request.onsuccess = () => resolve(request.result ?? emptyLedger)
      request.onerror = () => reject(request.error)
    })
  } finally { db.close() }
}

// Read and update within one transaction so edits from two tabs don't drop entries.
export async function updateLedger(update: (current: Ledger) => Ledger): Promise<Ledger> {
  const db = await open()
  try {
    return await new Promise<Ledger>((resolve, reject) => {
      const tx = db.transaction('local', 'readwrite')
      const store = tx.objectStore('local')
      const read = store.get(key)
      let result = emptyLedger
      read.onsuccess = () => {
        try {
          result = update(read.result ?? emptyLedger)
          if (result.entries.length > 1500) throw new Error('Guest storage is full')
          if (result.consent) store.put(result, key)
          else store.delete(key)
        } catch (error) { reject(error); tx.abort() }
      }
      tx.oncomplete = () => resolve(result)
      tx.onerror = tx.onabort = () => reject(tx.error ?? new Error('Guest data was not saved'))
    })
  } finally { db.close() }
}

export function exportEntries(entries: Entry[]) {
  const contents = JSON.stringify({ format: 'ezcare-guest-v1', exportedAt: new Date().toISOString(), entries }, null, 2)
  const url = URL.createObjectURL(new Blob([contents], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'ezcare-guest-records.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const measurements = {
  'Blood pressure': 'mmHg', 'Heart rate': 'bpm', Weight: 'kg', 'Blood glucose': 'mg/dL',
  'Oxygen saturation': '%', Temperature: '°C',
} as const
export type Measurement = keyof typeof measurements
export const localDay = (value = new Date()) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`

export function entry(kind: EntryKind, title: string, value: string, at: string, note = '', id: string = crypto.randomUUID()): Entry {
  return { id, kind, title: title.trim(), value: value.trim(), at, note: note.trim() }
}
