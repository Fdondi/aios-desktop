import { useNavigate } from 'react-router'
import { api } from '@/lib/api'
import { useStore } from '@/lib/store'
import { useExtras } from '@/lib/extras'
import type { Conversation } from '@/lib/types'
import { formatDollars, resourceById } from '@/data/resources'
import { Button } from '@/components/ui/button'
import { Callout } from '@/components/ui/feedback'

/**
 * Why a linked cloud AI model did not answer (Option 1): the monthly limit, the key, the account's
 * credit, or the provider being busy or out of reach. Nothing was sent, the message is back in the
 * box, and the way on is one press: fix it on Add resources to my AI, or move back to this computer.
 */
export function ResourceRefusal({ conversation, resourceId, resourceName }: { conversation: Conversation; resourceId: string | undefined; resourceName: string }) {
  const navigate = useNavigate()
  const code = useStore((s) => (s.resourceRefusal?.conversation_id === conversation.id ? s.resourceRefusal.code : null))
  const limit = useExtras((s) => s.linkedResources.find((r) => r.id === resourceId)?.monthly_limit ?? null)
  if (!code || conversation.current_provider !== 'resource') return null
  const entry = resourceId ? resourceById(resourceId) : undefined
  const provider = entry?.provider ?? 'The provider'
  const name = entry?.name ?? resourceName

  const moveBack = (
    <Button variant="ghost" size="sm" onClick={() => api.conversations.setProvider(conversation.id, 'local', false)}>
      Move back to this computer
    </Button>
  )
  const toResources = (label: string) => (
    <Button variant="secondary" size="sm" onClick={() => navigate('/resources')}>
      {label}
    </Button>
  )
  const actions = (first: React.ReactNode) => (
    <div className="flex flex-wrap items-center gap-2">
      {first}
      {moveBack}
    </div>
  )

  if (code === 'resource_limit_reached') {
    return (
      <Callout tone="caution" compact className="mb-3" title={limit !== null ? `${name} has reached the ${formatDollars(limit)} monthly limit you set` : `${name} has reached the monthly limit you set`} action={actions(toResources('Change the limit'))}>
        Nothing was sent. Raise the limit on Add resources to my AI, or carry on on this computer.
      </Callout>
    )
  }
  if (code === 'resource_key_rejected') {
    return (
      <Callout tone="deny" compact className="mb-3" title={`${provider} refused the API key`} action={actions(toResources(`Link ${name} again`))}>
        Nothing was sent. The key may have been deleted or replaced. Link {name} again with a current key, or move the conversation back to this computer.
      </Callout>
    )
  }
  if (code === 'resource_not_linked') {
    return (
      <Callout tone="deny" compact className="mb-3" title={`${name} is not linked any more`} action={actions(toResources(`Link ${name} again`))}>
        Link it again on Add resources to my AI, or move the conversation back to this computer.
      </Callout>
    )
  }
  if (code === 'resource_no_credit') {
    return (
      <Callout tone="deny" compact className="mb-3" title={`Your ${provider} account has no credit left.`} action={actions(null)}>
        Nothing was sent. Add credit with {provider}, or move the conversation back to this computer.
      </Callout>
    )
  }
  if (code === 'resource_busy') {
    return (
      <Callout tone="caution" compact className="mb-3" title={`${provider} is busy right now. Try again in a moment.`} action={actions(null)}>
        Nothing was sent. Your message is back in the box.
      </Callout>
    )
  }
  return (
    <Callout tone="deny" compact className="mb-3" title={`${name} can’t be reached`} action={actions(null)}>
      Nothing was sent. Check the internet connection, or move the conversation back to this computer.
    </Callout>
  )
}
