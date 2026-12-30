import '@fontsource/barlow/latin-400.css'
import '@fontsource/barlow/latin-500.css'
import '@fontsource/barlow/latin-600.css'
import './style.css'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { Board } from './board'

const board = new Board()
board.start()
createRoot(document.getElementById('page')!).render(<App board={board} />)
