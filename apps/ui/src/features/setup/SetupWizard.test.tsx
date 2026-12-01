import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router'
import { api } from '@/lib/api'
import { SetupWizard } from './SetupWizard'

/**
 * Offline package (MVP 10.1, AC-03): the wizard learns about the packaged model after its first
 * render. It used to call a store hook only while no package was known, so finding one changed
 * the number of hooks and React stopped the app ("Something went wrong").
 */
vi.mock('./tiers', async (actual) => ({
  ...(await actual<typeof import('./tiers')>()),
  usableTier: (tier: string | null) => tier,
  tierEntry: () => ({ entry_id: 'packaged', tier: 'small' }),
}))
vi.mock('@/data/catalogue', async (actual) => ({
  ...(await actual<typeof import('@/data/catalogue')>()),
  catalogueEntry: (id: string | null | undefined) => (id === 'packaged' ? { entry_id: 'packaged', tier: 'small' } : undefined),
}))

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('setup wizard with an offline package', () => {
  it('keeps working once the packaged model is found', async () => {
    const found = vi.spyOn(api.models, 'packageFiles').mockResolvedValue([{ entry_id: 'packaged' }] as Awaited<ReturnType<typeof api.models.packageFiles>>)
    const errors = vi.spyOn(console, 'error').mockImplementation(() => {})
    render(<MemoryRouter><SetupWizard /></MemoryRouter>)
    await waitFor(() => expect(found).toHaveBeenCalled())
    await new Promise((r) => setTimeout(r, 0)) // the render after the package is known
    expect(errors).not.toHaveBeenCalled()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
