import { MotionConfig } from 'motion/react'
import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import Landing from '@/features/landing/Landing'
import { quick } from '@/lib/motion'

const Shell = lazy(() => import('./Shell'))
const AskView = lazy(() => import('@/features/ask/AskView'))
const DocumentsView = lazy(() => import('@/features/documents/DocumentsView'))
const HowView = lazy(() => import('@/features/how/HowView'))
const XrayView = lazy(() => import('@/features/xray/XrayView'))

export function App() {
  return (
    <MotionConfig reducedMotion="user" transition={quick}>
      <BrowserRouter>
        <Suspense fallback={null}>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route element={<Shell />}>
              <Route path="/ask" element={<AskView />} />
              <Route path="/documents" element={<DocumentsView />} />
              <Route path="/how-it-works" element={<HowView />} />
              <Route path="/x-ray" element={<XrayView />} />
            </Route>
            <Route path="/desk" element={<Navigate to="/ask" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </MotionConfig>
  )
}
