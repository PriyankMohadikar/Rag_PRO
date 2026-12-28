import { Link } from 'react-router'
import { useMemora } from '@/app/store'
import './subject.css'

/** Which question is being explained. */
export function SubjectPicker({ turnId, question }: { turnId: string | null; question: string }) {
  const turns = useMemora((s) => s.turns)
  const select = useMemora((s) => s.selectTurn)
  const choices = turns.filter((t) => t.answer && t.answer.kind !== 'clarify')

  if (!turnId)
    return (
      <p className="subject">
        <strong>{question}</strong>
        <span className="quiet">This is an example. <Link to="/ask" className="link">Ask your own question</Link> and it will show up here.</span>
      </p>
    )
  return (
    <div className="subject">
      {choices.length < 2 ? (
        <strong>{question}</strong>
      ) : (
        <label>
          <span className="visually-hidden">Question to explain</span>
          <select value={turnId} onChange={(e) => select(e.target.value)}>
            {choices.map((t) => <option key={t.id} value={t.id}>{t.question}</option>)}
          </select>
        </label>
      )}
    </div>
  )
}
