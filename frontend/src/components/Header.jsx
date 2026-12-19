import {
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react'


export default function Header({
  title,
  collapsed,
  mobileOpen,
  onToggleSidebar,
  onOpenMobileMenu,
}) {

  const SidebarIcon = collapsed
    ? PanelLeftOpen
    : PanelLeftClose

  return (
    <header className="sticky top-0 z-20
                       flex h-16 shrink-0
                       items-center gap-3
                       border-b border-app-border
                       bg-app-sidebar px-4
                       sm:px-6">


      {/* Mobile menu */}
      <button
        type="button"
        onClick={onOpenMobileMenu}
        aria-label="Open navigation"
        aria-controls="mobile-navigation"
        aria-expanded={mobileOpen}
        className="rounded-lg p-2
                   text-app-muted
                   hover:bg-app-hover
                   hover:text-app-text
                   md:hidden"
      >

        <Menu size={24} />

      </button>


      {/* Desktop sidebar toggle */}
      <button
        type="button"
        onClick={onToggleSidebar}
        aria-label={
          collapsed
            ? 'Expand sidebar'
            : 'Collapse sidebar'
        }
        title={
          collapsed
            ? 'Expand sidebar'
            : 'Collapse sidebar'
        }
        aria-expanded={!collapsed}
        aria-controls="desktop-sidebar"
        className="hidden rounded-lg p-2
                   text-app-muted
                   hover:bg-app-hover
                   hover:text-app-text
                   lg:inline-flex"
      >

        <SidebarIcon size={21} />

      </button>


      <h1 className="truncate text-lg
                     font-semibold text-app-text">

        {title}

      </h1>

    </header>
  )
}