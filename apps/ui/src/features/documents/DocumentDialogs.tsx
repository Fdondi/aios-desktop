import { ConfirmDialog } from '@/components/ui/overlays'
import { answerRestricted, useSaveQuestion } from './saving'

/** Save a copy from a Restricted project (C19, design 29): asked every time. */
export function DocumentDialogs() {
  const question = useSaveQuestion((s) => s.question)
  return (
    <ConfirmDialog
      open={!!question}
      onOpenChange={(o) => {
        if (!o) answerRestricted(false)
      }}
      title="Save a copy outside AIOS?"
      description={`${question?.project ?? 'This project'} is a Restricted project. Once saved, the copy is a normal file: AIOS no longer encrypts it or knows where it goes. Keep it somewhere that suits its Restricted label.`}
      confirmLabel="Save a copy"
      onConfirm={() => answerRestricted(true)}
    />
  )
}
