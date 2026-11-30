import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, describe, expect, it } from 'vitest'
import { api } from '@/lib/api'
import { refreshConversations, refreshProjects } from '@/bridge/live'
import { useStore } from '@/lib/store'
import { CreateWorkspaceDialog } from './WorkspaceSwitcher'

// No window.aios in tests: the calls go to the simulated backend (src/bridge/sim), whose sample
// data is one workspace ("My Workspace") with every sample project in it.
const st = () => useStore.getState()

beforeAll(async () => {
  await refreshProjects()
  await refreshConversations()
})

afterEach(cleanup)

describe('workspaces', () => {
  it('opens on the first workspace and shows only its projects', () => {
    const first = st().workspaces[0]!
    expect(first.name).toBe('My Workspace')
    expect(st().ui.workspaceId).toBe(first.id)
    expect(st().projects.length).toBeGreaterThan(1)
    expect(st().projects.every((p) => p.workspace_id === first.id)).toBe(true)
  })

  it('a new workspace comes with its first project, and is all the menu shows', async () => {
    const before = st().ui.workspaceId
    const made = await api.workspaces.create({ name: '  Clients ', firstProjectName: 'Acme onboarding' })
    expect(st().ui.workspaceId).toBe(made.workspaceId)
    expect(st().ui.workspaceId).not.toBe(before)
    expect(st().workspaces.map((w) => w.name)).toEqual(['My Workspace', 'Clients'])
    expect(st().projects.map((p) => p.name)).toEqual(['Acme onboarding'])
    expect(st().conversations).toEqual([]) // nothing of the other workspace stays loaded
    expect(st().ui.lastProjectId).toBe(made.projectId)
    // The choice is kept for the next launch (an id only, never a name).
    expect(JSON.parse(localStorage.getItem('aios-ui-v1') ?? '{}').workspaceId).toBe(made.workspaceId)
  })

  it('a new project goes into the workspace that is shown', async () => {
    const project = await api.projects.create({ name: 'Second', classification: 'restricted' })
    expect(project?.workspace_id).toBe(st().ui.workspaceId)
    expect(st().projects.map((p) => p.name).sort()).toEqual(['Acme onboarding', 'Second'])
  })

  it('search only finds what is in the workspace that is shown', async () => {
    const clients = st().ui.workspaceId!
    const first = st().workspaces[0]!.id
    await api.workspaces.switchTo(first)
    const word = st().projects.length ? 'lease' : ''
    const here = await api.search(word)
    expect(here.length).toBeGreaterThan(0)
    await api.workspaces.switchTo(clients)
    expect(await api.search(word)).toEqual([])
  })

  it('switching back shows the first workspace again, untouched', async () => {
    await api.workspaces.switchTo(st().workspaces[0]!.id)
    expect(st().projects.some((p) => p.name === 'Second')).toBe(false)
    expect(st().projects.length).toBeGreaterThan(1)
  })

  it('a workspace name can be changed but not to one that is taken', async () => {
    const clients = st().workspaces.find((w) => w.name === 'Clients')!
    await api.workspaces.rename(clients.id, 'Customers')
    expect(st().workspaces.map((w) => w.name)).toEqual(['My Workspace', 'Customers'])
    await expect(api.workspaces.rename(clients.id, 'my workspace')).rejects.toThrow(/already exists/)
    await expect(api.workspaces.create({ name: 'CUSTOMERS', firstProjectName: 'X' })).rejects.toThrow(/already exists/)
  })
})

describe('New workspace dialog', () => {
  const open = () =>
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<CreateWorkspaceDialog open onOpenChange={() => undefined} />} />
          <Route path="/projects/:projectId" element={<p>project page</p>} />
        </Routes>
      </MemoryRouter>,
    )

  it('needs both names before it can create', async () => {
    open()
    const create = screen.getByRole<HTMLButtonElement>('button', { name: 'Create workspace' })
    expect(create.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('Workspace name'), { target: { value: 'Research' } })
    expect(create.disabled).toBe(true)
    fireEvent.change(screen.getByLabelText('First project name'), { target: { value: 'Market scan' } })
    expect(create.disabled).toBe(false)
    fireEvent.click(create)
    await screen.findByText('project page') // opens on the first project
    expect(st().workspaces.at(-1)?.name).toBe('Research')
    expect(st().projects.map((p) => p.name)).toEqual(['Market scan'])
  })

  it('says so when the name is taken, and stays open', async () => {
    open()
    fireEvent.change(screen.getByLabelText('Workspace name'), { target: { value: 'research' } })
    fireEvent.change(screen.getByLabelText('First project name'), { target: { value: 'Y' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create workspace' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toMatch(/already exists/))
  })
})
