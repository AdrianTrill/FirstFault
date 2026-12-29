import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Investigation } from './components/Investigation.tsx'
import './index.css'
import type { Page } from './types.ts'

const page = JSON.parse(document.getElementById('investigation')!.textContent) as Page

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Investigation page={page} />
  </StrictMode>,
)
