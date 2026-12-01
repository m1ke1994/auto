// A historical version owns its page plan; the project plan is only the active one.
export function versionPlan(version, activePages) {
  if (!version || !Object.hasOwn(version, 'pages')) return Array.isArray(activePages) ? activePages : []
  return Array.isArray(version.pages) ? version.pages : []
}

export function previewPageList(activePages, historical, candidate, compareVersion) {
  const version = candidate ? (compareVersion === 'candidate' ? candidate : null) : historical
  return [{slug:'home',title:'Главная'}, ...versionPlan(version,activePages)]
}

export function safePreviewPage(pages, selected) {
  return pages.some(page => page.slug === selected) ? selected : 'home'
}

export function pagePlanDiff(current, target) {
  if (!Array.isArray(current) || !Array.isArray(target)) return null
  const from = new Map(current.map(page => [page.slug,page.title]))
  const to = new Map(target.map(page => [page.slug,page.title]))
  return {
    added: target.filter(page => !from.has(page.slug)),
    removed: current.filter(page => !to.has(page.slug)),
    renamed: target.filter(page => from.has(page.slug) && from.get(page.slug) !== page.title)
      .map(page => ({slug:page.slug,before:from.get(page.slug),after:page.title}))
  }
}
