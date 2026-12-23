import { useEffect, useRef } from 'react'
import { BarChart, LineChart } from 'echarts/charts'
import { AriaComponent, GridComponent, TooltipComponent } from 'echarts/components'
import { init, use as register } from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'
import type { Dataset, Point } from '../api'

register([BarChart, LineChart, GridComponent, TooltipComponent, AriaComponent, SVGRenderer])

// oxlint-disable-next-line react/only-export-components
/** Axis range covering every series given, always including zero so bars are never truncated. */
export function sharedRange(...series: Point[][]): [number, number] {
  const all = series.flat().map((p) => Number(p.value)).filter(Number.isFinite)
  const lo = Math.min(0, ...all)
  const hi = Math.max(0, ...all)
  const raw = (hi - lo || 1) / 4
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)!
  const clean = (v: number) => Number(v.toPrecision(12))
  return [clean(Math.floor(lo / step) * step), clean(Math.ceil((hi * 1.05) / step) * step)]
}

export function Chart({ dataset, points = dataset.points, range = sharedRange(points), changed = [], name, height = 260 }: {
  dataset: Dataset; points?: Point[]; range?: [number, number]; changed?: string[]; name: string; height?: number
}) {
  const box = useRef<HTMLDivElement>(null)
  const key = JSON.stringify([dataset, points, range, changed])
  useEffect(() => {
    if (!box.current) return
    const chart = init(box.current, undefined, { renderer: 'svg', width: box.current.clientWidth || 400, height })
    const line = dataset.chart_type === 'line'
    const font = { color: '#4d5b58', fontSize: 12, fontFamily: 'inherit' }
    const labels = points.length <= 10
    chart.setOption({
      animation: false,
      grid: { left: 8, right: 16, top: 28, bottom: 4, containLabel: true },
      tooltip: {
        trigger: line ? 'axis' : 'item', renderMode: 'richText',
        formatter: (p: unknown) => {
          const q = (Array.isArray(p) ? p[0] : p) as { dataIndex: number }
          const pt = points[q.dataIndex]
          return `${pt.name}: ${pt.value}${dataset.unit ? ` ${dataset.unit}` : ''}`
        },
      },
      xAxis: {
        type: 'category', data: points.map((p) => p.name), axisTick: { show: false },
        axisLabel: { ...font, hideOverlap: true, width: 90, overflow: 'truncate' }, axisLine: { lineStyle: { color: '#75827f' } },
      },
      yAxis: {
        type: 'value', min: range[0], max: range[1], name: dataset.unit, nameTextStyle: { ...font, align: 'left' },
        axisLabel: font, splitLine: { lineStyle: { color: '#e3e8e6' } },
      },
      series: [{
        type: dataset.chart_type, barMaxWidth: 56, symbol: 'circle', symbolSize: 9,
        lineStyle: { width: 2, color: '#00897b' },
        label: { show: labels, position: 'top', ...font, color: '#17211f' },
        data: points.map((p) => {
          const moved = changed.includes(p.name)
          return {
            value: Number(p.value), symbol: moved ? 'diamond' : 'circle', symbolSize: moved ? 14 : 9,
            label: { formatter: moved ? `${p.value} \u25C6` : p.value, fontWeight: moved ? 700 : 400 },
            itemStyle: {
              color: moved ? '#c2410c' : '#00897b', borderRadius: Number(p.value) >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4],
              ...(moved && !line ? { decal: { symbol: 'rect', dashArrayX: [1, 0], dashArrayY: [2, 5], rotation: -Math.PI / 4, color: 'rgba(255,255,255,.55)' } } : {}),
            },
          }
        }),
      }],
    })
    const watch = new ResizeObserver(() => box.current?.clientWidth && chart.resize({ width: box.current.clientWidth, height }))
    watch.observe(box.current)
    return () => { watch.disconnect(); chart.dispose() }
    // `key` captures every input by value.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, height])

  const summary = points.map((p) => `${p.name} ${p.value}${changed.includes(p.name) ? ' (changed)' : ''}`).join(', ')
  return (
    <div role="img" aria-label={`${name}. ${dataset.chart_type === 'line' ? 'Line' : 'Bar'} chart${dataset.unit ? `, ${dataset.unit}` : ''}: ${summary}.`}>
      <div ref={box} aria-hidden="true" style={{ height }} />
    </div>
  )
}
