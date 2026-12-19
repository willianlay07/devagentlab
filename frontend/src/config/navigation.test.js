import {
  describe,
  it,
  expect,
} from 'vitest'

import {
  getNavigationState,
} from './navigation.js'


describe('Application navigation', () => {

  it('resolves the dashboard route', () => {

    expect(
      getNavigationState('/dashboard'),
    ).toEqual({
      title: 'Dashboard',
      activePath: '/dashboard',
    })
  })


  it('resolves the new project route', () => {

    expect(
      getNavigationState('/projects/new'),
    ).toEqual({
      title: 'New Project',
      activePath: '/projects/new',
    })
  })


  it('resolves the projects route', () => {

    expect(
      getNavigationState('/projects'),
    ).toEqual({
      title: 'My Projects',
      activePath: '/projects',
    })
  })


  it('keeps My Projects active in the workspace', () => {

    expect(
      getNavigationState('/projects/proj_test'),
    ).toEqual({
      title: 'Agent Workspace',
      activePath: '/projects',
    })
  })


  it('handles trailing slashes', () => {

    expect(
      getNavigationState('/projects/'),
    ).toEqual({
      title: 'My Projects',
      activePath: '/projects',
    })
  })


  it('handles unknown routes', () => {

    expect(
      getNavigationState('/unknown'),
    ).toEqual({
      title: 'DevAgent Lab',
      activePath: null,
    })
  })

})