import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Dashboard } from '@/lib/types';

export type Metric = 'bookings' | 'revenue';

const fmtDate = (d: string) => new Date(d + 'T00:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' });

const NEUTRAL = '#d9d0c3';
const ACCENT = '#c2410c';
const GRID = '#e8e1d5';
const MONO = '"JetBrains Mono", ui-monospace, monospace';
const tick = { fontSize: 12, fill: '#7b7266', fontFamily: MONO };

export default function TrendChart({ trend, metric }: { trend: Dashboard['trend']; metric: Metric }) {
  const [hover, setHover] = useState<number | null>(null);
  const data = trend.map((t) => ({ date: t.date, value: metric === 'bookings' ? t.bookings : t.revenue_cents / 100 }));
  // Neutral steps for every day; the accent marks the hovered day, or the latest day at rest.
  const marked = hover ?? data.length - 1;
  // thin x ticks so labels stay readable: ~7 labels regardless of range
  const interval = Math.max(0, Math.ceil(data.length / 7) - 1);
  return (
    <div className="h-[300px] w-full" aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap="24%"
          onMouseMove={(s) => { const i = Number(s?.activeTooltipIndex); setHover(Number.isFinite(i) ? i : null); }} onMouseLeave={() => setHover(null)}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="date" tickFormatter={fmtDate} tick={tick} interval={interval} minTickGap={28} axisLine={false} tickLine={false} tickMargin={8} />
          <YAxis tick={tick} width={48} axisLine={false} tickLine={false} allowDecimals={false}
            tickFormatter={(v: number) => (metric === 'revenue' ? `$${v}` : String(v))} />
          <Tooltip cursor={{ fill: 'rgb(31 27 22 / 0.04)' }} labelFormatter={(l) => fmtDate(String(l))}
            formatter={(v) => [metric === 'revenue' ? `$${Number(v).toFixed(2)} (simulated)` : String(v), metric === 'revenue' ? 'Revenue' : 'Bookings']}
            contentStyle={{ borderRadius: 8, border: '1px solid rgb(31 27 22 / 0.09)', background: '#fdfbf7', boxShadow: '0 12px 32px rgb(31 27 22 / 0.10)', fontSize: 12, fontFamily: MONO, color: '#1f1b16' }}
            labelStyle={{ color: '#5e554a', marginBottom: 4 }} itemStyle={{ color: '#1f1b16' }} />
          <Bar dataKey="value" radius={[2, 2, 0, 0]} maxBarSize={28} isAnimationActive={false}>
            {data.map((d, i) => <Cell key={d.date} fill={i === marked ? ACCENT : NEUTRAL} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
