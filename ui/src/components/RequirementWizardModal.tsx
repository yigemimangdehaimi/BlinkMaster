import React from 'react'
import { X } from 'lucide-react'
import { StagedPatch } from '../types'
import { RequirementWorkbenchPane } from './RequirementWorkbenchPane'

interface Props {
  open: boolean
  onClose: () => void
  onCommitted: (result: { bom_path: string; spec_path: string; patch: StagedPatch }) => void
}

/** Thin compatibility wrapper around the full-tab RequirementWorkbenchPane v2.0. */
export const RequirementWizardModal: React.FC<Props> = ({ open, onClose, onCommitted }) => {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={onClose}>
      <div className="relative w-[1180px] h-[720px] max-w-[96vw] max-h-[92vh] rounded-md overflow-hidden border border-[#454545] shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <button onClick={onClose} className="absolute top-2 right-2 z-20 p-1 rounded bg-[#2d2d34] hover:bg-[#3f3f48] text-[#ddd]" title="关闭"><X size={14} /></button>
        <RequirementWorkbenchPane onCommitted={onCommitted} onNotify={() => {}} />
      </div>
    </div>
  )
}
