import {
  describe,
  it,
  expect,
  vi,
} from 'vitest'

import {
  ApiError,
  createApiClient,
} from './client.js'


const BASE_URL = 'http://127.0.0.1:8000/api'


function jsonResponse(data, status = 200) {
  return new Response(
    JSON.stringify(data),
    {
      status,
      headers: {
        'Content-Type': 'application/json',
      },
    },
  )
}


describe('DevAgent API client', () => {

  it('sends GET requests with session credentials', async () => {
    const fetcher = vi.fn().mockResolvedValue(
      jsonResponse({
        status: 'ok',
      }),
    )

    const api = createApiClient(
      BASE_URL,
      fetcher,
    )

    const result = await api.request('/health')

    expect(result.status).toBe('ok')

    expect(fetcher).toHaveBeenCalledWith(
      `${BASE_URL}/health`,
      expect.objectContaining({
        method: 'GET',
        credentials: 'include',
      }),
    )
  })


  it('includes the CSRF token in POST requests', async () => {
    const fetcher = vi.fn().mockResolvedValue(
      jsonResponse({
        project_id: 'proj_test',
      }, 201),
    )

    const api = createApiClient(
      BASE_URL,
      fetcher,
    )

    api.setCsrfToken('test-csrf-token')

    await api.request('/projects', {
      method: 'POST',
      body: {
        name: 'Portfolio',
      },
    })

    const options = fetcher.mock.calls[0][1]

    expect(options.headers['X-CSRF-Token'])
      .toBe('test-csrf-token')

    expect(options.headers['Content-Type'])
      .toBe('application/json')

    expect(JSON.parse(options.body))
      .toEqual({
        name: 'Portfolio',
      })
  })


  it('does not include CSRF in GET requests', async () => {
    const fetcher = vi.fn().mockResolvedValue(
      jsonResponse([]),
    )

    const api = createApiClient(
      BASE_URL,
      fetcher,
    )

    api.setCsrfToken('test-csrf-token')

    await api.request('/projects')

    const options = fetcher.mock.calls[0][1]

    expect(options.headers['X-CSRF-Token'])
      .toBeUndefined()
  })


  it('throws ApiError for unsuccessful requests', async () => {
    const fetcher = vi.fn().mockResolvedValue(
      jsonResponse({
        detail: 'Authentication required.',
      }, 401),
    )

    const api = createApiClient(
      BASE_URL,
      fetcher,
    )

    await expect(
      api.request('/projects'),
    ).rejects.toMatchObject({
      name: 'ApiError',
      status: 401,
      message: 'Authentication required.',
    })
  })


  it('handles empty 204 responses', async () => {
    const fetcher = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 204,
      }),
    )

    const api = createApiClient(
      BASE_URL,
      fetcher,
    )

    const result = await api.request('/projects/proj_test', {
      method: 'DELETE',
    })

    expect(result).toBeNull()
  })


  it('rejects paths outside the API prefix', async () => {
    const fetcher = vi.fn()

    const api = createApiClient(
      BASE_URL,
      fetcher,
    )

    await expect(
      api.request('/../private'),
    ).rejects.toThrow('Invalid API path.')

    expect(fetcher).not.toHaveBeenCalled()
  })


  it('rejects unexpected non-JSON responses', async () => {
    const fetcher = vi.fn().mockResolvedValue(
      new Response('<html></html>', {
        status: 200,
        headers: {
          'Content-Type': 'text/html',
        },
      }),
    )

    const api = createApiClient(
      BASE_URL,
      fetcher,
    )

    await expect(
      api.request('/health'),
    ).rejects.toBeInstanceOf(ApiError)
  })

})

describe("Session expiration handling", () => {
  function unauthorizedResponse() {
    return new Response(
      JSON.stringify({ detail: "Unauthorized" }),
      {
        status: 401,
        headers: {
          "Content-Type": "application/json",
        },
      }
    );
  }

  it("notifies when a protected request returns 401", async () => {
    const fetcher = vi.fn(async () =>
      unauthorizedResponse()
    );

    const client = createApiClient(
      "http://127.0.0.1:8000/api",
      fetcher
    );

    const handler = vi.fn();

    client.setUnauthorizedHandler(handler);

    await expect(
      client.request("/projects")
    ).rejects.toMatchObject({ status: 401 });

    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("does not notify for invalid login credentials", async () => {
    const client = createApiClient(
      "http://127.0.0.1:8000/api",
      async () => unauthorizedResponse()
    );

    const handler = vi.fn();

    client.setUnauthorizedHandler(handler);

    await expect(
      client.request("/auth/login", {
        method: "POST",
        body: {
          username: "admin",
          password: "wrong",
        },
      })
    ).rejects.toMatchObject({ status: 401 });

    expect(handler).not.toHaveBeenCalled();
  });

  it("ignores errors from older session requests", async () => {
    let resolveResponse;

    const fetcher = () =>
      new Promise((resolve) => {
        resolveResponse = resolve;
      });

    const client = createApiClient(
      "http://127.0.0.1:8000/api",
      fetcher
    );

    const handler = vi.fn();

    client.setUnauthorizedHandler(handler);

    const request = client.request("/projects");

    client.setCsrfToken("new-session-token");
    resolveResponse(unauthorizedResponse());

    await expect(request).rejects.toMatchObject({
      status: 401,
    });

    expect(handler).not.toHaveBeenCalled();
  });
});