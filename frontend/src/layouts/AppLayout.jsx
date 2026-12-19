import {
  useEffect,
  useRef,
  useState,
} from 'react'

import {
  Outlet,
  useLocation,
} from 'react-router'

import Sidebar from '../components/Sidebar.jsx'
import Header from '../components/Header.jsx'

import {
  getNavigationState,
} from '../config/navigation.js'


export default function AppLayout() {

  const location = useLocation()

  const drawerRef = useRef(null)

  const [collapsed, setCollapsed] = useState(false)

  const [mobileOpen, setMobileOpen] = useState(false)

  const {
    title,
    activePath,
  } = getNavigationState(location.pathname)


  function toggleSidebar() {
    setCollapsed((previous) => !previous)
  }


  function openMobileMenu() {
    const drawer = drawerRef.current

    if (drawer && !drawer.open) {

      drawer.showModal()

      setMobileOpen(true)
    }
  }


  function closeMobileMenu() {
    const drawer = drawerRef.current

    if (drawer?.open) {
      drawer.close()
    }
  }


  // Close the drawer after route changes
  useEffect(() => {

    if (drawerRef.current?.open) {
      drawerRef.current.close()
    }

  }, [location.pathname])


  // Close the mobile drawer when switching
  // to tablet or desktop screen sizes.
  useEffect(() => {

    const mediaQuery = window.matchMedia(
      '(min-width: 768px)',
    )

    function handleResize(event) {

      if (
        event.matches &&
        drawerRef.current?.open
      ) {
        drawerRef.current.close()
      }
    }

    mediaQuery.addEventListener(
      'change',
      handleResize,
    )

    return () => {
      mediaQuery.removeEventListener(
        'change',
        handleResize,
      )
    }

  }, [])


  return (
    <div className="flex min-h-dvh
                    bg-app-bg text-app-text">


      {/* Keyboard accessibility */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only
                   focus:fixed focus:left-4
                   focus:top-4 focus:z-50
                   focus:rounded-lg
                   focus:bg-app-primary
                   focus:px-4 focus:py-2
                   focus:text-white"
      >
        Skip to content
      </a>


      {/* Desktop and tablet sidebar */}
      <aside
        id="desktop-sidebar"
        className={`
          sticky top-0 hidden h-dvh
          shrink-0 border-r border-app-border
          bg-app-sidebar transition-[width]
          duration-200 md:flex

          ${collapsed
            ? 'w-20'
            : 'w-20 lg:w-64'}
        `}
      >

        <Sidebar
          activePath={activePath}
          pathname={location.pathname}
          collapsed={collapsed}
        />

      </aside>


      {/* Mobile navigation drawer */}
      <dialog
        id="mobile-navigation"
        ref={drawerRef}
        aria-label="Navigation menu"
        onClose={() => setMobileOpen(false)}
        onClick={(event) => {
          if (event.target === event.currentTarget) {
            closeMobileMenu()
          }
        }}
        className="fixed inset-y-0 left-0 right-auto
                   m-0 h-dvh max-h-none
                   w-[min(18rem,85vw)]
                   max-w-none overflow-hidden
                   border-r border-app-border
                   bg-app-sidebar text-app-text
                   backdrop:bg-black/60"
      >

        <Sidebar
          activePath={activePath}
          pathname={location.pathname}
          mobile
          onNavigate={closeMobileMenu}
          onClose={closeMobileMenu}
        />

      </dialog>


      {/* Main application area */}
      <div className="flex min-w-0 flex-1 flex-col">

        <Header
          title={title}
          collapsed={collapsed}
          mobileOpen={mobileOpen}
          onToggleSidebar={toggleSidebar}
          onOpenMobileMenu={openMobileMenu}
        />

        <main
          id="main-content"
          tabIndex={-1}
          className="min-w-0 flex-1
                     p-4 sm:p-6 lg:p-8"
        >

          <Outlet />

        </main>

      </div>

    </div>
  )
}