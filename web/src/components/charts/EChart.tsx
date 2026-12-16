import { BarChart, CustomChart, LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { SVGRenderer } from 'echarts/renderers';
import { useEffect, useRef } from 'react';
import { useSettings } from '../../lib/settings';

echarts.use([BarChart, CustomChart, LineChart, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

/** Colour names come from styles/tokens.css, so charts follow the theme. */
export type Palette = Record<'rain' | 'irrigation' | 'et' | 'model' | 'soil' | 'stress' | 'reference' | 'text' | 'border', string>;
export type BuildOption = (c: Palette) => echarts.EChartsCoreOption;
const NAMES: (keyof Palette)[] = ['rain', 'irrigation', 'et', 'model', 'soil', 'stress', 'reference', 'text', 'border'];

export function EChart({ build, label }: { build: BuildOption; label: string }) {
  const host = useRef<HTMLDivElement>(null);
  const { dark } = useSettings();
  useEffect(() => {
    const chart = echarts.init(host.current!, undefined, { renderer: 'svg' });
    const css = getComputedStyle(document.documentElement);
    const palette = Object.fromEntries(NAMES.map((n) => [n, css.getPropertyValue(`--${n}`).trim()])) as Palette;
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    chart.setOption({
      animation: !reduce, textStyle: { color: palette.text, fontFamily: css.getPropertyValue('--font-body') },
      grid: { left: 8, right: 12, top: 40, bottom: 4, containLabel: true }, tooltip: { trigger: 'axis', confine: true },
      legend: { top: 0, left: 0, textStyle: { color: palette.text } }, ...build(palette),
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(host.current!);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [build, dark]);
  return <div ref={host} className="chart" role="img" aria-label={label} />;
}
