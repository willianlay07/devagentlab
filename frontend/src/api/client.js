
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  'http://127.0.0.1:8000/api'


export const PREVIEW_ORIGIN =
  import.meta.env.VITE_PREVIEW_ORIGIN ||
  'http://localhost:8001'


export class ApiError extends Error {
  constructor(status, message) {
    super(message)

    this.name = 'ApiError'
    this.status = status
  }
}


export function createApiClient(
  baseUrl,
  fetcher = (...args) => fetch(...args),
) {
  let csrfToken = null
  let unauthorizedHandler = null
  let authVersion = 0


  function setCsrfToken(token) {
    csrfToken = token
    authVersion += 1
  }


  function setUnauthorizedHandler(handler) {
    unauthorizedHandler = handler
  }


  async function request(
    path,
    {
      method = "GET",
      body,
      signal,
      responseType = "json",
    } = {},
  ) {
    const requestAuthVersion = authVersion

    if (
      !path.startsWith('/') ||
      path.startsWith('//')
    ) {
      throw new TypeError('Invalid API path.')
    }

    const base = new URL(
      baseUrl,
      globalThis.location?.origin,
    )

    const prefix = base.pathname.replace(/\/+$/, '')

    const url = new URL(
      `${base.origin}${prefix}${path}`,
    )

    if (
      url.origin !== base.origin ||
      !url.pathname.startsWith(`${prefix}/`)
    ) {
      throw new TypeError('Invalid API path.')
    }

    const requestMethod = method.toUpperCase()

    const headers = {
      Accept:
        responseType === 'blob'
          ? 'application/zip, application/json'
          : 'application/json',
    }

    if (body !== undefined) {
      headers['Content-Type'] = 'application/json'
    }

    const safeMethods = [
      'GET',
      'HEAD',
      'OPTIONS',
    ]

    if (
      csrfToken &&
      !safeMethods.includes(requestMethod)
    ) {
      headers['X-CSRF-Token'] = csrfToken
    }

    const response = await fetcher(
      url.toString(),
      {
        method: requestMethod,
        headers,
        credentials: 'include',
        cache: 'no-store',
        redirect: 'error',
        signal,
        body:
          body !== undefined
            ? JSON.stringify(body)
            : undefined,
      },
    )

    // Handle expired authentication sessions
    if (
      response.status === 401 &&
      requestAuthVersion === authVersion &&
      !path.startsWith('/auth/') &&
      !signal?.aborted
    ) {
      unauthorizedHandler?.()
    }

    if (
      response.ok &&
      responseType === 'blob'
    ) {
      const contentType = response.headers
        .get('Content-Type')
        ?.split(';')[0]
        .trim()
        .toLowerCase()

      if (contentType !== 'application/zip') {
        throw new ApiError(
          502,
          'The server did not return a valid ZIP response.',
        )
      }

      return response.blob()
    }

    if (response.status === 204) {
      return null
    }

    const contentType =
      response.headers.get('content-type') || ''

    const data = contentType.includes('application/json')
      ? await response.json()
      : null

    if (!response.ok) {
      const message =
        typeof data?.detail === 'string'
          ? data.detail
          : `Request failed (${response.status}).`

      throw new ApiError(
        response.status,
        message,
      )
    }

    if (data === null) {
      throw new ApiError(
        response.status,
        'Expected a JSON response.',
      )
    }

    return data
  }

  return {
    request,
    setCsrfToken,
    setUnauthorizedHandler,
  }
}


export const api = createApiClient(
  API_BASE_URL,
)
