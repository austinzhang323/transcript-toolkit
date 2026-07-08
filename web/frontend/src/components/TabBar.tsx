const TABS = [
  'Pipeline',
  'Convert',
  'Correct',
  'Validate',
  'Filter',
  'Speed Up',
  'Transcribe',
] as const

export type TabName = (typeof TABS)[number]

interface Props {
  active: TabName
  onSelect: (tab: TabName) => void
  disabled?: boolean
}

export function TabBar({ active, onSelect, disabled }: Props) {
  return (
    <nav className="tab-bar">
      {TABS.map((tab) => (
        <button
          key={tab}
          type="button"
          className={active === tab ? 'tab active' : 'tab'}
          onClick={() => onSelect(tab)}
          disabled={disabled}
        >
          {tab}
        </button>
      ))}
    </nav>
  )
}
