import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} }
HTMLCanvasElement.prototype.getContext = () => null
globalThis.scrollTo = vi.fn() as unknown as typeof scrollTo
afterEach(() => { cleanup(); vi.unstubAllGlobals(); location.hash = '' })
