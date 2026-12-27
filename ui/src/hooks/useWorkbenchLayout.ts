import React, { useEffect, useState } from 'react'
import { SettingsSectionId } from '../types'

const LAYOUT_KEY = 'blinkmaster_layout_v1'

export interface LayoutPrefs {
  leftW: number
  rightW: number
  bottomH: number
  showLeft: boolean
  showRight: boolean
  showBottom: boolean
}

export const DEFAULT_LAYOUT: LayoutPrefs = {
  leftW: 256,
  rightW: 320,
  bottomH: 236,
  showLeft: true,
  showRight: true,
  showBottom: true,
}

function loadLayout(): LayoutPrefs {
  try {
    const raw = localStorage.getItem(LAYOUT_KEY)
    if (raw) {
      return { ...DEFAULT_LAYOUT, ...JSON.parse(raw) }
    }
  } catch {}
  return DEFAULT_LAYOUT
}

interface Options {
  onOpenQuickInput: (prefix: '' | '@' | '>') => void
  onOpenSettings: (section?: SettingsSectionId, jsonMode?: boolean) => void
  onOpenArch?: () => void
}

export function useWorkbenchLayout({ onOpenQuickInput, onOpenSettings, onOpenArch }: Options) {
  const [layout, setLayout] = useState<LayoutPrefs>(loadLayout)

  useEffect(() => {
    try {
      localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout))
    } catch {}
  }, [layout])

  // Global VS Code keyboard shortcuts
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey
      if (mod && e.shiftKey && e.key.toLowerCase() === 'p') {
        e.preventDefault()
        onOpenQuickInput('>')
      } else if (e.key === 'F1') {
        e.preventDefault()
        onOpenQuickInput('>')
      } else if (mod && e.shiftKey && e.key.toLowerCase() === 'o') {
        e.preventDefault()
        onOpenQuickInput('@')
      } else if (mod && !e.shiftKey && e.key.toLowerCase() === 'p') {
        e.preventDefault()
        onOpenQuickInput('')
      } else if (mod && !e.altKey && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        setLayout((l) => ({ ...l, showLeft: !l.showLeft }))
      } else if (mod && e.altKey && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        setLayout((l) => ({ ...l, showRight: !l.showRight }))
      } else if (mod && e.key.toLowerCase() === 'j') {
        e.preventDefault()
        setLayout((l) => ({ ...l, showBottom: !l.showBottom }))
      } else if (mod && e.key === ',') {
        e.preventDefault()
        onOpenSettings('ai_models', false)
      } else if (mod && e.shiftKey && e.key.toLowerCase() === 'a' && onOpenArch) {
        e.preventDefault()
        onOpenArch()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onOpenQuickInput, onOpenSettings, onOpenArch])

  // Pointer-capture resizable Sash drag helper (VS Code sash parity)
  const startSashDrag = (kind: 'left' | 'right' | 'bottom', e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault()
    e.currentTarget.setPointerCapture(e.pointerId)
    const startX = e.clientX
    const startY = e.clientY
    const startLayout = { ...layout }

    const onMove = (ev: PointerEvent) => {
      if (kind === 'left') {
        setLayout((l) => ({ ...l, leftW: Math.max(180, Math.min(480, startLayout.leftW + (ev.clientX - startX))), showLeft: true }))
      } else if (kind === 'right') {
        setLayout((l) => ({ ...l, rightW: Math.max(250, Math.min(540, startLayout.rightW - (ev.clientX - startX))), showRight: true }))
      } else {
        setLayout((l) => ({ ...l, bottomH: Math.max(140, Math.min(480, startLayout.bottomH - (ev.clientY - startY))), showBottom: true }))
      }
    }
    const onUp = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }

  return { layout, setLayout, startSashDrag, resetLayout: () => setLayout(DEFAULT_LAYOUT) }
}
