export function draftKey(projectId) {
  return typeof projectId === 'string' && /^[0-9a-f-]{36}$/i.test(projectId) ? `tn:studio:draft:v1:${projectId}` : null
}

export function copyDraft(draft) {
  return JSON.parse(JSON.stringify(draft || {}))
}

export function cleanDraft(catalog, draft) {
  if (!catalog || !Array.isArray(catalog.fields) || !draft || typeof draft !== 'object' || Array.isArray(draft)) return {}
  const fields = new Map(catalog.fields.map(f => [f.id, f]))
  const result = {}
  for (const [id, value] of Object.entries(draft)) {
    if (Object.keys(result).length >= 12) break
    const field = fields.get(id)
    if (!field || !/^[0-9a-f]{32}$/.test(id) || !value || typeof value !== 'object' || Array.isArray(value)) continue
    const entry = {}
    if (typeof value.text === 'string' && value.text.length <= 500 && value.text !== field.text) entry.text = value.text
    if (field.styles !== null && value.styles && typeof value.styles === 'object' && !Array.isArray(value.styles)) {
      const styles = {}
      let valid = true
      for (const [key, val] of Object.entries(value.styles)) {
        const color = (catalog.color_properties || []).includes(key) && typeof val === 'string' && /^#[0-9a-f]{6}$/i.test(val)
        const choice = Array.isArray(catalog.style_choices?.[key]) && catalog.style_choices[key].includes(val)
        if (!color && !choice) { valid = false; break }
        styles[key] = val
      }
      const signature = obj => JSON.stringify(Object.entries(obj || {}).sort(([a],[b]) => a.localeCompare(b)))
      if (valid && signature(styles) !== signature(field.styles)) entry.styles = styles
    }
    if (Object.keys(entry).length) result[id] = entry
  }
  return result
}

export function saveDraft(storage, projectId, catalog, draft) {
  const key = draftKey(projectId)
  if (!key || !catalog?.expected_version || !catalog?.source_fingerprint) return false
  try {
    const changes = cleanDraft(catalog, draft)
    if (!Object.keys(changes).length) storage.removeItem(key)
    else storage.setItem(key, JSON.stringify({version:catalog.expected_version,fingerprint:catalog.source_fingerprint,changes}))
    return true
  } catch { return false }
}

export function loadDraft(storage, projectId, catalog) {
  const key = draftKey(projectId)
  if (!key || !catalog) return {}
  try {
    const raw = storage.getItem(key)
    if (!raw || raw.length > 20000) return {}
    const data = JSON.parse(raw)
    if (data.version !== catalog.expected_version || data.fingerprint !== catalog.source_fingerprint) return {}
    return cleanDraft(catalog, data.changes)
  } catch { return {} }
}

export function clearDraft(storage, projectId, version) {
  const key = draftKey(projectId)
  if (!key) return false
  try {
    const raw = storage.getItem(key)
    if (!version || (raw && JSON.parse(raw).version === version)) storage.removeItem(key)
    return true
  } catch { return false }
}

export function recordUndo(stack, draft) {
  return [...stack.slice(-29), copyDraft(draft)]
}

export function moveHistory(from, to, current) {
  if (!from.length) return null
  return {draft:copyDraft(from[from.length-1]),from:from.slice(0,-1),to:recordUndo(to,current)}
}

export function hasDraft(storage, projectId, version) {
  const key = draftKey(projectId)
  if (!key || !version) return false
  try {
    const raw = storage.getItem(key)
    if (!raw || raw.length > 20000) return false
    const data = JSON.parse(raw)
    return data.version === version && !!data.changes && Object.keys(data.changes).length > 0
  } catch { return false }
}
