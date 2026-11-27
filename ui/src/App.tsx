import { useState } from 'react'
import { Header } from './components/Header'
import { Findings } from './components/Findings'
import { Evaluation } from './components/Evaluation'
import { Rejected } from './components/Rejected'

export function App() {
  const [currentTab, setCurrentTab] = useState<'findings' | 'evaluation' | 'rejected'>('findings')
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    try {
      const savedTheme = localStorage.getItem('recoup-theme') as 'light' | 'dark' | null
      if (savedTheme) return savedTheme
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
    } catch {
      return 'light'
    }
  })

  function toggleTheme() {
    const nextTheme = theme === 'light' ? 'dark' : 'light'
    setTheme(nextTheme)
    document.documentElement.setAttribute('data-theme', nextTheme)
    try {
      localStorage.setItem('recoup-theme', nextTheme)
    } catch {
      // Ignore storage errors
    }
  }

  return (
    <div className="app-container">
      <Header
        currentTab={currentTab}
        onSelectTab={setCurrentTab}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
      <main>
        {currentTab === 'findings' && <Findings />}
        {currentTab === 'evaluation' && <Evaluation />}
        {currentTab === 'rejected' && <Rejected />}
      </main>
    </div>
  )
}

export default App
