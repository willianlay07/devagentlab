import { useEffect, useState } from 'react'

import {
  Terminal,
  CircleCheck,
  CircleAlert,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react'

import {
  api,
  API_BASE_URL,
} from '../api/client.js'


export default function SetupPage() {
  const [attempt, setAttempt] = useState(0)

  const [connection, setConnection] = useState({
    status: 'checking',
    message: 'Checking backend connection...',
  })


  useEffect(() => {
    const controller = new AbortController()

    async function checkHealth() {
      try {
        const result = await api.request(
          '/health',
          {
            signal: controller.signal,
          },
        )

        if (
          result?.status !== 'ok' ||
          result?.service !== 'devagent-lab'
        ) {
          throw new Error(
            'Unexpected backend health response.',
          )
        }

        if (!controller.signal.aborted) {
          setConnection({
            status: 'connected',
            message: 'FastAPI backend is connected.',
          })
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setConnection({
            status: 'failed',
            message:
              error.message ||
              'Unable to connect to backend.',
          })
        }
      }
    }

    checkHealth()

    return () => controller.abort()
  }, [attempt])


  function retryConnection() {
    setConnection({
      status: 'checking',
      message: 'Checking backend connection...',
    })

    setAttempt((previous) => previous + 1)
  }


  return (
    <main className="flex min-h-dvh items-center
                     justify-center bg-app-bg
                     px-4 py-10">

      <section className="w-full max-w-lg rounded-2xl
                          border border-app-border
                          bg-app-surface p-6
                          sm:p-8">

        <div className="mb-6 flex items-center gap-3">

          <div className="rounded-xl
                          bg-app-primary p-3">

            <Terminal
              size={28}
              className="text-white"
            />

          </div>

          <div>
            <h1 className="text-2xl font-semibold
                           tracking-tight">

              DevAgent Lab

            </h1>

            <p className="text-sm text-app-muted">
              Autonomous AI Coding Agent
            </p>
          </div>

        </div>

        <div className="mb-6 border-t
                        border-app-border" />

        <h2 className="mb-4 text-lg font-semibold">
          Frontend Setup
        </h2>

        <div className="mb-4 flex items-center
                        gap-3 rounded-xl
                        border border-app-border
                        bg-app-bg p-4">

          <CircleCheck className="text-app-success" />

          <div>
            <p className="font-medium">
              React & Tailwind CSS
            </p>

            <p className="text-sm text-app-muted">
              Frontend initialized
            </p>
          </div>

        </div>

        <div
          role="status"
          aria-live="polite"
          className="flex items-start gap-3
                     rounded-xl border
                     border-app-border
                     bg-app-bg p-4"
        >

          {connection.status === 'checking' && (
            <LoaderCircle
              className="shrink-0 animate-spin
                         text-app-primary"
            />
          )}

          {connection.status === 'connected' && (
            <CircleCheck
              className="shrink-0 text-app-success"
            />
          )}

          {connection.status === 'failed' && (
            <CircleAlert
              className="shrink-0 text-app-danger"
            />
          )}

          <div className="min-w-0">

            <p className="font-medium">
              Backend connection
            </p>

            <p className="mt-1 text-sm
                          text-app-muted">

              {connection.message}

            </p>

            <p className="mt-2 break-all
                          font-mono text-xs
                          text-app-muted">

              {API_BASE_URL}

            </p>

          </div>

        </div>

        <button
          type="button"
          onClick={retryConnection}
          disabled={connection.status === 'checking'}
          className="mt-6 flex w-full items-center
                     justify-center gap-2 rounded-lg
                     bg-app-primary px-4 py-3
                     text-sm font-medium text-white
                     transition-colors
                     hover:bg-app-primary-hover
                     disabled:cursor-not-allowed
                     disabled:opacity-50"
        >

          <RefreshCw size={16} />

          Check Connection

        </button>

      </section>

    </main>
  )
}