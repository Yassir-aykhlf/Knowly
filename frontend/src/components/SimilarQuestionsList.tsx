import { Link } from 'react-router-dom'

import { AnswerStatus } from './QuestionCard'
import type { SearchResult } from '../lib/types'

type Props = {
  enabled: boolean
  items: SearchResult[] | null
  variant: 'inline' | 'sidebar'
  emptyText: string
  idleText?: string
}

export default function SimilarQuestionsList({
  enabled,
  items,
  variant,
  emptyText,
  idleText,
}: Props) {
  if (!enabled && variant === 'inline') return null

  const isSidebar = variant === 'sidebar'
  const content = (
    <>
      {isSidebar ? (
        <h2 className="ah-overline mb-2">Similar questions</h2>
      ) : (
        <p className="ah-overline mb-1.5">Similar questions</p>
      )}

      {!enabled ? (
        idleText && <p className="text-body-sm leading-relaxed text-ink-muted">{idleText}</p>
      ) : items === null ? (
        <div
          className={`space-y-2.5 ${isSidebar ? 'py-1' : 'py-1.5'}`}
          role="status"
          aria-label="Looking for similar questions"
        >
          {isSidebar && <div className="ah-skeleton h-3.5 w-full" />}
          <div className="ah-skeleton h-3.5 w-4/5" />
          <div className="ah-skeleton h-3.5 w-3/5" />
        </div>
      ) : items.length === 0 ? (
        <p className={isSidebar ? 'text-body-sm leading-relaxed text-ink-muted' : 'py-1 text-body text-ink-muted'}>
          {emptyText}
        </p>
      ) : (
        <ul className={isSidebar ? '-mx-2' : undefined}>
          {items.map((item) => (
            <li key={item.id}>
              <Link
                to={`/questions/${item.id}`}
                className={
                  isSidebar
                    ? 'flex flex-col items-start gap-1.5 rounded-lg px-2 py-2 no-underline transition-colors hover:bg-accent-wash'
                    : '-mx-2 flex items-center justify-between gap-3 rounded-lg px-2 py-2 no-underline transition-colors hover:bg-accent-wash'
                }
              >
                <span
                  className={`break-words text-body font-medium text-ink ${
                    isSidebar ? 'leading-snug' : 'min-w-0'
                  }`}
                >
                  {item.title}
                </span>
                <AnswerStatus count={item.answer_count} accepted={item.has_accepted_answer} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  )

  if (isSidebar) {
    return (
      <section className="ah-card p-4 lg:p-5" aria-live="polite">
        {content}
      </section>
    )
  }

  return (
    <div className="border-t border-line bg-surface-raised px-4 py-3.5 lg:px-5" aria-live="polite">
      {content}
    </div>
  )
}
