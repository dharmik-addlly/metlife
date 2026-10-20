import {
  Bar,
  BarChart as RBarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart as RLineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const AXIS = { fontSize: 11, fill: "var(--text-3)" };
const GRID = "var(--border)";

/* The first colour is the theme's own accent, so a chart that has one series
   reads in the same blue as every other progress bar and selection. Violet is
   kept for the end of the list: it means "made by AIAE" everywhere else, so it
   should not be what an ordinary series defaults to. */
const PALETTE = [
  "var(--primary)",
  "var(--success-600)",
  "var(--warning-500)",
  "var(--danger-600)",
  "var(--ai-500)",
  "var(--blue-300)",
];

const fmt = (value, unit) => {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const n =
    typeof value === "number"
      ? value.toLocaleString("en-IN", { maximumFractionDigits: 2 })
      : value;
  return unit ? `${n}${unit === "%" ? "%" : ` ${unit}`}` : n;
};

function ChartTooltip({ unit = "", active, payload, label }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="rounded-ctl border border-line bg-surface px-3 py-2 shadow-md">
      {label !== undefined && (
        <p className="text-[11px] leading-4 font-semibold text-ink">{label}</p>
      )}
      {payload.map((row) => (
        <p
          key={row.dataKey}
          className="mt-0.5 flex items-center gap-2 text-[11px] leading-4 text-ink-2"
        >
          <span
            className="h-2 w-2 shrink-0 rounded-full"
            style={{ background: row.color || row.stroke }}
            aria-hidden="true"
          />
          <span className="font-medium">{row.name}</span>
          <span className="ml-auto font-semibold text-ink tabular-nums">
            {fmt(row.value, unit)}
          </span>
        </p>
      ))}
    </div>
  );
}

/**
 * A themed line chart. One series by default; extra series are drawn in
 * secondary colours. A threshold draws a limit line; a window (from/to)
 * draws a highlighted band.
 */
export function LineChart({
  title,
  labels = [],
  series = [],
  unit = "",
  threshold,
  window,
  height = 240,
  xEvery,
  xTitle,
  yMax,
  yMin,
  className = "",
}) {
  const data = labels.map((label, index) => {
    const point = { label };
    series.forEach((item) => {
      point[item.label] = item.values?.[index];
    });
    return point;
  });

  const every = xEvery || Math.max(1, Math.ceil(labels.length / 6));
  const colors = ["var(--primary)", "var(--success-600)", "var(--warning-600)"];

  return (
    <figure className={`m-0 ${className}`}>
      {title && (
        <figcaption className="mb-2 text-[13px] leading-5 font-semibold text-ink">
          {title}
        </figcaption>
      )}
      <div style={{ width: "100%", height }}>
        <ResponsiveContainer width="100%" height="100%">
          <RLineChart
            data={data}
            margin={{ top: 8, right: 12, bottom: xTitle ? 18 : 4, left: 0 }}
          >
            <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="label"
              tick={AXIS}
              tickLine={false}
              axisLine={{ stroke: GRID }}
              interval={every - 1}
              label={
                xTitle
                  ? {
                      value: xTitle,
                      position: "insideBottom",
                      offset: -12,
                      style: AXIS,
                    }
                  : undefined
              }
            />
            <YAxis
              tick={AXIS}
              tickLine={false}
              axisLine={false}
              width={44}
              domain={[yMin ?? "auto", yMax ?? "auto"]}
              tickFormatter={(value) => fmt(value)}
            />
            <Tooltip
              content={<ChartTooltip unit={unit} />}
              cursor={{ stroke: "var(--n-300)", strokeDasharray: "3 3" }}
            />
            {window && (
              <ReferenceArea
                x1={labels[window.from]}
                x2={labels[window.to]}
                fill="var(--warning-50)"
                fillOpacity={0.7}
                ifOverflow="extendDomain"
                label={
                  window.label
                    ? {
                        value: window.label,
                        position: "insideTop",
                        style: { ...AXIS, fill: "var(--warning-700)" },
                      }
                    : undefined
                }
              />
            )}
            {threshold !== undefined && (
              <ReferenceLine
                y={threshold}
                stroke="var(--danger-600)"
                strokeDasharray="4 4"
                label={{
                  value: `Limit ${fmt(threshold, unit)}`,
                  position: "insideTopRight",
                  style: { ...AXIS, fill: "var(--danger-700)" },
                }}
              />
            )}
            {series.map((item, index) => (
              <Line
                key={item.label}
                type="monotone"
                dataKey={item.label}
                name={item.label}
                stroke={item.color ?? colors[index % colors.length]}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 3 }}
                isAnimationActive={false}
              />
            ))}
          </RLineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/**
 * A themed bar chart. Vertical by default; `orientation="horizontal"` lays the
 * bars on their side. A band (from/to) highlights a peak.
 */
export function BarChart({
  title,
  items = [],
  unit = "",
  orientation = "vertical",
  height = 160,
  labelEvery,
  band,
  yMax,
  color,
  className = "",
}) {
  const data = items.map((item, index) => ({
    label: item.label,
    value: item.value,
    fill: color ?? item.color ?? PALETTE[index % PALETTE.length],
  }));
  const every = labelEvery || Math.max(1, Math.ceil(items.length / 8));

  if (orientation === "horizontal") {
    return (
      <figure className={`m-0 ${className}`}>
        {title && (
          <figcaption className="mb-2 text-[13px] leading-5 font-semibold text-ink">
            {title}
          </figcaption>
        )}
        <div style={{ width: "100%", height: Math.max(height, items.length * 32) }}>
          <ResponsiveContainer width="100%" height="100%">
            <RBarChart
              data={data}
              layout="vertical"
              margin={{ top: 4, right: 16, bottom: 4, left: 8 }}
            >
              <CartesianGrid stroke={GRID} strokeDasharray="3 3" horizontal={false} />
              <XAxis
                type="number"
                tick={AXIS}
                tickLine={false}
                axisLine={{ stroke: GRID }}
                tickFormatter={(value) => fmt(value)}
              />
              <YAxis
                type="category"
                dataKey="label"
                tick={AXIS}
                tickLine={false}
                axisLine={false}
                width={150}
              />
              <Tooltip content={<ChartTooltip unit={unit} />} cursor={{ fill: "var(--n-50)" }} />
              <Bar
                dataKey="value"
                name={title || "Value"}
                radius={[0, 4, 4, 0]}
                isAnimationActive={false}
              >
                {data.map((entry) => (
                  <Cell key={entry.label} fill={entry.fill} />
                ))}
              </Bar>
            </RBarChart>
          </ResponsiveContainer>
        </div>
      </figure>
    );
  }

  const maxBar = yMax ?? Math.max(...items.map((item) => item.value), 1) * 1.1;

  return (
    <figure className={`m-0 ${className}`}>
      {title && (
        <figcaption className="mb-2 text-[13px] leading-5 font-semibold text-ink">
          {title}
        </figcaption>
      )}
      <div style={{ width: "100%", height }}>
        <ResponsiveContainer width="100%" height="100%">
          <RBarChart
            data={data}
            margin={{ top: 8, right: 8, bottom: 4, left: 0 }}
          >
            <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="label"
              tick={AXIS}
              tickLine={false}
              axisLine={{ stroke: GRID }}
              interval={every - 1}
            />
            <YAxis
              tick={AXIS}
              tickLine={false}
              axisLine={false}
              width={44}
              domain={[0, maxBar]}
              tickFormatter={(value) => fmt(value)}
            />
            <Tooltip content={<ChartTooltip unit={unit} />} cursor={{ fill: "var(--n-50)" }} />
            {band && (
              <ReferenceArea
                x1={items[band.from]?.label}
                x2={items[band.to]?.label}
                fill="var(--warning-50)"
                fillOpacity={0.7}
              />
            )}
            <Bar
              dataKey="value"
              name={title || "Value"}
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            >
              {data.map((entry) => (
                <Cell key={entry.label} fill={entry.fill} />
              ))}
            </Bar>
          </RBarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/** A compact trend line for KPI tiles. */
export function Sparkline({ points = [], className = "", tone = "ai" }) {
  if (!points || points.length < 2) return null;
  const rows = points.map((value, index) => ({ index, value }));
  const stroke =
    tone === "success"
      ? "var(--success-600)"
      : tone === "danger"
        ? "var(--danger-600)"
        : "var(--primary)";

  return (
    <div className={className} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <RLineChart data={rows} margin={{ top: 2, right: 2, bottom: 2, left: 2 }}>
          <Line
            type="monotone"
            dataKey="value"
            stroke={stroke}
            strokeWidth={1.75}
            dot={false}
            isAnimationActive={false}
          />
        </RLineChart>
      </ResponsiveContainer>
    </div>
  );
}
