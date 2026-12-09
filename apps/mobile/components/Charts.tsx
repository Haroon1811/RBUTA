import { View } from 'react-native';
import Svg, { G, Line, Polyline, Rect } from 'react-native-svg';

import type { Candle } from '../lib/market';
import { theme } from '../lib/theme';

type Overlay = { values: Array<number | null>; color: string };

function points(values: Array<number | null>, width: number, height: number, min: number, max: number): string {
  const step = width / Math.max(1, values.length - 1);
  const span = max - min || 1;
  return values
    .map((value, index) => (value === null ? null : `${(index * step).toFixed(1)},${(height - ((value - min) / span) * height).toFixed(1)}`))
    .filter(Boolean)
    .join(' ');
}

export function PriceChart({ candles, mode, overlays = [], width, height = 220 }: { candles: Candle[]; mode: 'line' | 'candles'; overlays?: Overlay[]; width: number; height?: number }) {
  const values = candles.flatMap((candle) => [candle.high, candle.low]);
  overlays.forEach((overlay) => overlay.values.forEach((value) => value !== null && values.push(value)));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const y = (value: number) => height - ((value - min) / span) * height;
  const slot = width / Math.max(1, candles.length);
  return (
    <View accessibilityRole="image" accessibilityLabel="Simulated price chart">
      <Svg width={width} height={height}>
        {[0.25, 0.5, 0.75].map((fraction) => (
          <Line key={fraction} x1={0} x2={width} y1={height * fraction} y2={height * fraction} stroke={theme.line} strokeWidth={1} />
        ))}
        {mode === 'line' ? (
          <Polyline points={points(candles.map((candle) => candle.close), width, height, min, max)} fill="none" stroke={theme.ink} strokeWidth={1.6} />
        ) : (
          candles.map((candle, index) => {
            const up = candle.close >= candle.open;
            const color = up ? theme.green : theme.coral;
            const x = index * slot + slot / 2;
            const top = y(Math.max(candle.open, candle.close));
            return (
              <G key={candle.t}>
                <Line x1={x} x2={x} y1={y(candle.high)} y2={y(candle.low)} stroke={color} strokeWidth={1} />
                <Rect x={x - Math.max(1, slot * 0.35)} y={top} width={Math.max(2, slot * 0.7)} height={Math.max(1, y(Math.min(candle.open, candle.close)) - top)} fill={color} />
              </G>
            );
          })
        )}
        {overlays.map((overlay, index) => {
          const step = width / Math.max(1, overlay.values.length - 1);
          const line = overlay.values
            .map((value, i) => (value === null ? null : `${(mode === 'candles' ? i * slot + slot / 2 : i * step).toFixed(1)},${y(value).toFixed(1)}`))
            .filter(Boolean)
            .join(' ');
          return <Polyline key={index} points={line} fill="none" stroke={overlay.color} strokeWidth={1.3} />;
        })}
      </Svg>
    </View>
  );
}

export function OscillatorChart({ lines, bars, width, height = 90, bounds, guides = [] }: { lines: Overlay[]; bars?: Array<number | null>; width: number; height?: number; bounds?: [number, number]; guides?: number[] }) {
  const all = [...lines.flatMap((line) => line.values), ...(bars ?? [])].filter((value): value is number => value !== null);
  const min = bounds ? bounds[0] : Math.min(...all, 0);
  const max = bounds ? bounds[1] : Math.max(...all, 0);
  const span = max - min || 1;
  const y = (value: number) => height - ((value - min) / span) * height;
  const count = lines[0]?.values.length ?? bars?.length ?? 1;
  const slot = width / Math.max(1, count);
  return (
    <Svg width={width} height={height}>
      {guides.map((guide) => (
        <Line key={guide} x1={0} x2={width} y1={y(guide)} y2={y(guide)} stroke={theme.line} strokeDasharray="4 3" strokeWidth={1} />
      ))}
      {bars?.map((value, index) =>
        value === null ? null : (
          <Rect key={index} x={index * slot} y={Math.min(y(value), y(0))} width={Math.max(1, slot * 0.8)} height={Math.abs(y(value) - y(0))} fill={value >= 0 ? theme.green : theme.coral} opacity={0.5} />
        ),
      )}
      {lines.map((line, index) => (
        <Polyline key={index} points={line.values.map((value, i) => (value === null ? null : `${(i * slot + slot / 2).toFixed(1)},${y(value).toFixed(1)}`)).filter(Boolean).join(' ')} fill="none" stroke={line.color} strokeWidth={1.3} />
      ))}
    </Svg>
  );
}

export function Sparkline({ values, width, height = 70, color = theme.green }: { values: number[]; width: number; height?: number; color?: string }) {
  if (values.length < 2) return null;
  return (
    <Svg width={width} height={height}>
      <Polyline points={points(values, width, height, Math.min(...values), Math.max(...values))} fill="none" stroke={color} strokeWidth={1.6} />
    </Svg>
  );
}
