interface HeaderProps {
  currentTab: 'findings' | 'evaluation' | 'rejected'
  onSelectTab: (tab: 'findings' | 'evaluation' | 'rejected') => void
  theme: 'light' | 'dark'
  onToggleTheme: () => void
}

export function Header({ currentTab, onSelectTab, theme, onToggleTheme }: HeaderProps) {
  return (
    <header className="app-header">
      <div className="header-left">
        <span className="wordmark">RECOUP</span>
        <span className="header-tagline">Revenue recovery for payment ledgers</span>
      </div>
      <div className="header-right">
        <button
          className={`nav-button ${currentTab === 'findings' ? 'active' : ''}`}
          onClick={() => onSelectTab('findings')}
        >
          Findings
        </button>
        <button
          className={`nav-button ${currentTab === 'evaluation' ? 'active' : ''}`}
          onClick={() => onSelectTab('evaluation')}
        >
          Evaluation
        </button>
        <button
          className={`nav-button ${currentTab === 'rejected' ? 'active' : ''}`}
          onClick={() => onSelectTab('rejected')}
        >
          Rejected
        </button>
        <button
          className="theme-toggle-btn"
          onClick={onToggleTheme}
          aria-label="Switch between light and dark mode"
        >
          {theme === 'light' ? 'Dark mode' : 'Light mode'}
        </button>
      </div>
    </header>
  )
}
