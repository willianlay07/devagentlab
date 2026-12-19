export const NAVIGATION_ITEMS = [
  {
    key: 'dashboard',
    label: 'Dashboard',
    path: '/dashboard',
  },
  {
    key: 'new-project',
    label: 'New Project',
    path: '/projects/new',
  },
  {
    key: 'projects',
    label: 'My Projects',
    path: '/projects',
  },
]


export function getNavigationState(pathname) {
  const path = pathname.replace(/\/+$/, '') || '/'

  const item = NAVIGATION_ITEMS.find(
    (entry) => entry.path === path,
  )

  if (item) {
    return {
      title: item.label,
      activePath: item.path,
    }
  }

  if (/^\/projects\/[^/]+$/.test(path)) {
    return {
      title: 'Agent Workspace',
      activePath: '/projects',
    }
  }

  return {
    title: 'DevAgent Lab',
    activePath: null,
  }
}