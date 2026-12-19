import { Link } from 'react-router'

import { useState } from "react";
import { useAuth } from "../context/authContext.js";

import {
  Terminal,
  LayoutDashboard,
  SquarePlus,
  FolderOpen,
  Activity,
  X,
  CircleUserRound,
  LogOut,
} from 'lucide-react'

import {
  NAVIGATION_ITEMS,
} from '../config/navigation.js'


const NAVIGATION_ICONS = {
  dashboard: LayoutDashboard,
  'new-project': SquarePlus,
  projects: FolderOpen,
}


export default function Sidebar({
  activePath,
  pathname,
  collapsed = false,
  mobile = false,
  onNavigate,
  onClose,
}) {

  const labelClass = mobile
    ? 'block'
    : collapsed
      ? 'sr-only'
      : 'sr-only lg:not-sr-only'

  const alignmentClass = mobile
    ? 'justify-start'
    : collapsed
      ? 'justify-center'
      : 'justify-center lg:justify-start'

  const { user, logout, loggingOut } = useAuth();
  const [logoutError, setLogoutError] = useState("");

  async function handleLogout() {
    setLogoutError("");

    try {
      await logout();
    } catch {
      setLogoutError("Logout failed. Please try again.");
    }
  }

  return (
    <div className="flex h-full min-h-0 w-full
                    flex-col bg-app-sidebar">

      {/* Brand */}
      <div
        className={`flex h-16 shrink-0
                    items-center gap-3 border-b
                    border-app-border px-4
                    ${mobile
                      ? 'justify-between'
                      : alignmentClass}`}
      >

        <Link
          to="/dashboard"
          aria-label="DevAgent Lab dashboard"
          onClick={onNavigate}
          className={`flex min-w-0 items-center
                      gap-3 ${alignmentClass}`}
        >

          <div className="shrink-0 rounded-lg
                          bg-app-primary p-2.5">

            <Terminal
              size={22}
              className="text-white"
              aria-hidden="true"
            />

          </div>

          <div className={labelClass}>

            <p className="whitespace-nowrap
                          font-semibold text-app-text">

              DevAgent Lab

            </p>

            <p className="text-xs text-app-muted">
              Autonomous Coding Agent
            </p>

          </div>

        </Link>

        {mobile && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="rounded-lg p-2
                       text-app-muted
                       hover:bg-app-hover
                       hover:text-app-text"
          >
            <X size={22} />
          </button>
        )}

      </div>


      {/* Main navigation */}
      <nav
        aria-label="Main navigation"
        className="flex-1 space-y-1
                   overflow-y-auto p-3"
      >

        {NAVIGATION_ITEMS.map((item) => {

          const Icon = NAVIGATION_ICONS[item.key]

          const isActive = activePath === item.path

          return (
            <Link
              key={item.key}
              to={item.path}
              onClick={onNavigate}
              title={item.label}
              aria-label={item.label}
              aria-current={
                isActive
                  ? pathname === item.path
                    ? 'page'
                    : 'location'
                  : undefined
              }
              className={`
                flex min-h-11 items-center
                gap-3 rounded-lg px-3 py-2.5
                text-sm font-medium
                transition-colors

                ${alignmentClass}

                ${
                  isActive
                    ? 'bg-app-primary/15 text-indigo-300'
                    : `text-app-muted
                       hover:bg-app-hover
                       hover:text-app-text`
                }
              `}
            >

              <Icon
                size={20}
                className="shrink-0"
                aria-hidden="true"
              />

              <span className={labelClass}>
                {item.label}
              </span>

            </Link>
          )
        })}

      </nav>


      {/* Sidebar footer */}
      <div className="border-t border-app-border p-3">

        <Link
          to="/setup"
          onClick={onNavigate}
          title="Connection check"
          aria-label="Connection check"
          className={`flex min-h-11 items-center
                      gap-3 rounded-lg px-3
                      text-sm text-app-muted
                      hover:bg-app-hover
                      hover:text-app-text
                      ${alignmentClass}`}
        >

          <Activity
            size={20}
            className="shrink-0"
            aria-hidden="true"
          />

          <span className={labelClass}>
            Connection Check
          </span>

        </Link>

        <div className="mt-3 space-y-2 border-t border-app-border pt-3">
          <div className={`flex items-center gap-3 px-3 py-2 ${alignmentClass}`}>
            <CircleUserRound className="size-5 shrink-0 text-app-muted" />

            <span className={`min-w-0 truncate text-sm ${labelClass}`}>
              {user?.username}
            </span>
          </div>

          <button
            type="button"
            onClick={handleLogout}
            disabled={loggingOut}
            aria-label="Logout"
            title="Logout"
            className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-app-muted hover:bg-app-hover hover:text-app-danger disabled:opacity-50 ${alignmentClass}`}
          >
            <LogOut className="size-5 shrink-0" />

            <span className={`text-sm ${labelClass}`}>
              {loggingOut ? "Signing out..." : "Logout"}
            </span>
          </button>

          {logoutError && (
            <p
              role="alert"
              className="break-words text-xs text-app-danger"
            >
              {logoutError}
            </p>
          )}
        </div>

      </div>

    </div>
  )
}