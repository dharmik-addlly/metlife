import {
  Area,
  Bar,
  BarChart as RBarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  LabelList,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const AXIS = { fontSize: 11, fill: "var(--text-3)" };
const GRID = "var(--border)";

/* Single-series charts share the primary accent; extra series use status
   colours and additional blue shades. */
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

/** A tidy step for an axis: 1, 2, 2.5, 5 or 10 of some power of ten. */
const niceStep = (raw) => {
  if (!(raw > 0)) return 1;
  const power = 10 ** Math.floor(Math.log10(raw));
  const n = raw / power;
  const mult = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return mult * power;
};

/** Round a range out to clean ticks, so an axis reads 0 / 5 / 10 and not 4.55. */
const niceAxis = (min, max, wanted = 4) => {
  const step = niceStep((max - min) / wanted || 1);
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const ticks = [];
  for (let value = lo; value <= hi + step / 2; value += step) {
    ticks.push(Number(value.toFixed(6)));
  }
  return { domain: [lo, hi], ticks };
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
 * Which way a run of numbers is heading: the average of its last few points
 * against its first few, so one noisy end point does not decide it. Flat means
 * within one percent.
 */

function trendDirection(points = []) {
  const clean = points.filter((value) => typeof value === "number");
  if (clean.length < 2) return "flat";

  const span = Math.min(3, Math.floor(clean.length / 2));
  const mean = (list) => list.reduce((sum, value) => sum + value, 0) / list.length;
  const before = mean(clean.slice(0, span));
  const after = mean(clean.slice(-span));
  const scale = Math.max(Math.abs(before), Math.abs(after)) || 1;

  if (Math.abs(after - before) / scale < 0.01) return "flat";
  return after > before ? "up" : "down";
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
  /** A soft wash under the line. On by default for a single series. */
  area,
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
  const wash = area ?? series.length === 1;

  // Pad the range out to clean ticks. A limit is part of the range, so the
  // line is read against how much headroom it has left, not on its own.
  const values = series
    .flatMap((item) => item.values ?? [])
    .filter((value) => typeof value === "number");
  const axis = values.length
    ? niceAxis(
        yMin ?? Math.min(...values),
        yMax ?? Math.max(...values, threshold ?? -Infinity),
      )
    : null;

  return (
    <figure className={`m-0 ${className}`}>
      {title && (
        <figcaption className="mb-2 text-[13px] leading-5 font-semibold text-ink">
          {title}
        </figcaption>
      )}
      <div style={{ width: "100%", height }}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={data}
            margin={{ top: 12, right: 16, bottom: xTitle ? 18 : 4, left: 0 }}
          >
            <CartesianGrid stroke={GRID} vertical={false} />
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
              domain={axis?.domain ?? ["auto", "auto"]}
              ticks={axis?.ticks}
              tickFormatter={(value) => fmt(value)}
            />
            <Tooltip
              content={<ChartTooltip unit={unit} />}
              cursor={{ stroke: "var(--n-300)" }}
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
                ifOverflow="extendDomain"
                label={{
                  value: `Limit ${fmt(threshold, unit)}`,
                  position: "insideTopRight",
                  style: { ...AXIS, fill: "var(--danger-700)" },
                }}
              />
            )}
            {wash &&
              series.map((item, index) => (
                <Area
                  key={`${item.label}-wash`}
                  type="monotone"
                  dataKey={item.label}
                  stroke="none"
                  fill={item.color ?? colors[index % colors.length]}
                  fillOpacity={0.1}
                  isAnimationActive={false}
                  activeDot={false}
                  legendType="none"
                  tooltipType="none"
                />
              ))}
            {series.map((item, index) => {
              const color = item.color ?? colors[index % colors.length];
              const lastIndex = (item.values?.length ?? 0) - 1;

              return (
                <Line
                  key={item.label}
                  type="monotone"
                  dataKey={item.label}
                  name={item.label}
                  stroke={color}
                  strokeWidth={2}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  // Only the end of the line is marked, and its value is said
                  // beside it: the rest is for the axis and the tooltip.
                  dot={({ cx, cy, index: at, value, key }) =>
                    at === lastIndex && typeof cy === "number" ? (
                      <g key={key ?? at}>
                        <circle
                          cx={cx}
                          cy={cy}
                          r={4}
                          fill={color}
                          stroke="var(--bg-surface)"
                          strokeWidth={2}
                        />
                        <text
                          x={cx - 8}
                          y={cy - 13}
                          textAnchor="end"
                          style={{ fontSize: 11, fontWeight: 600, fill: "var(--text)" }}
                        >
                          {fmt(value, unit)}
                        </text>
                      </g>
                    ) : (
                      <g key={key ?? at} />
                    )
                  }
                  activeDot={{ r: 4, fill: color, stroke: "var(--bg-surface)", strokeWidth: 2 }}
                  isAnimationActive={false}
                />
              );
            })}
          </ComposedChart>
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
  /** Say each bar's share of the whole beside its value (horizontal only). */
  showShare = false,
  className = "",
}) {
  // One series is one colour: bars are not recoloured by position, because
  // position carries no meaning. A bar that does mean something sets its own.
  const data = items.map((item) => ({
    label: item.label,
    value: item.value,
    fill: color ?? item.color ?? PALETTE[0],
  }));
  const every = labelEvery || Math.max(1, Math.ceil(items.length / 8));

  if (orientation === "horizontal") {
    const total = items.reduce((sum, item) => sum + item.value, 0);
    // Room for the longest label, so a category never wraps into its neighbour.
    const longest = Math.max(...items.map((item) => item.label.length), 1);
    const labelWidth = Math.min(220, Math.max(110, Math.round(longest * 7.4) + 24));
    const rowHeight = 44;

    return (
      <figure className={`m-0 ${className}`}>
        {title && (
          <figcaption className="mb-2 text-[13px] leading-5 font-semibold text-ink">
            {title}
          </figcaption>
        )}
        <div style={{ width: "100%", height: Math.max(height, items.length * rowHeight + 8) }}>
          <ResponsiveContainer width="100%" height="100%">
            <RBarChart
              data={data}
              layout="vertical"
              margin={{ top: 4, right: showShare ? 88 : 56, bottom: 4, left: 0 }}
            >
              {/* Every bar is labelled at its tip, so the value axis is dropped. */}
              <XAxis type="number" hide domain={[0, "dataMax"]} />
              <YAxis
                type="category"
                dataKey="label"
                tick={{ ...AXIS, fontSize: 12, fill: "var(--text-2)" }}
                tickLine={false}
                axisLine={{ stroke: GRID }}
                width={labelWidth}
                interval={0}
              />
              <Tooltip
                content={<ChartTooltip unit={unit} />}
                cursor={{ fill: "var(--n-50)" }}
              />
              <Bar
                dataKey="value"
                name={title || "Value"}
                barSize={20}
                radius={[0, 4, 4, 0]}
                isAnimationActive={false}
              >
                {data.map((entry) => (
                  <Cell key={entry.label} fill={entry.fill} />
                ))}
                <LabelList
                  dataKey="value"
                  content={({ x, y, width, height: barHeight, value }) => (
                    <text
                      x={x + width + 8}
                      y={y + barHeight / 2}
                      dominantBaseline="central"
                      style={{ fontSize: 12 }}
                    >
                      <tspan fontWeight={600} fill="var(--text)">
                        {fmt(value)}
                      </tspan>
                      {showShare && total > 0 && (
                        <tspan dx={6} fill="var(--text-3)">
                          {Math.round((value / total) * 100)}%
                        </tspan>
                      )}
                    </text>
                  )}
                />
              </Bar>
            </RBarChart>
          </ResponsiveContainer>
        </div>
      </figure>
    );
  }

  const axis = niceAxis(0, yMax ?? Math.max(...items.map((item) => item.value), 1));
  const tallest = items.reduce(
    (best, item, index) => (item.value > items[best].value ? index : best),
    0,
  );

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
            <CartesianGrid stroke={GRID} vertical={false} />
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
              domain={axis.domain}
              ticks={axis.ticks}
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
              maxBarSize={24}
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            >
              {data.map((entry) => (
                <Cell key={entry.label} fill={entry.fill} />
              ))}
              {/* Only the tallest bar is said aloud; the axis and tooltip carry the rest. */}
              {items.length > 2 && (
                <LabelList
                  dataKey="value"
                  content={({ x, y, width, value, index }) =>
                    index === tallest ? (
                      <text
                        x={x + width / 2}
                        y={y - 6}
                        textAnchor="middle"
                        style={{ fontSize: 11, fontWeight: 600, fill: "var(--text)" }}
                      >
                        {fmt(value)}
                      </text>
                    ) : null
                  }
                />
              )}
            </Bar>
          </RBarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/**
 * A compact trend for KPI tiles. It is scaled to its own range, so a metric that
 * wobbles between 64 and 65.5 still shows the wobble; a soft wash sits under the
 * line and the latest point is marked.
 */
export function Sparkline({ points = [], className = "", tone = "auto" }) {
  if (!points || points.length < 2) return null;
  const rows = points.map((value, index) => ({ index, value }));
  // Green when it is climbing, red when it is falling, the theme's own colour
  // when it is level. A caller can still force a tone.
  const direction = tone === "auto" ? trendDirection(points) : null;
  const color =
    tone === "success" || direction === "up"
      ? "var(--success-600)"
      : tone === "danger" || direction === "down"
        ? "var(--danger-600)"
        : "var(--primary)";
  const low = Math.min(...points);
  const high = Math.max(...points);
  const pad = (high - low || Math.abs(high) || 1) * 0.18;
  const last = rows.length - 1;

  return (
    <div className={className} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 6, right: 6, bottom: 2, left: 2 }}>
          <YAxis hide domain={[low - pad, high + pad]} />
          <Area
            type="monotone"
            dataKey="value"
            stroke="none"
            fill={color}
            fillOpacity={0.1}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke={color}
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            dot={({ cx, cy, index, key }) =>
              index === last && typeof cy === "number" ? (
                <circle
                  key={key ?? index}
                  cx={cx}
                  cy={cy}
                  r={3.5}
                  fill={color}
                  stroke="var(--bg-surface)"
                  strokeWidth={2}
                />
              ) : (
                <g key={key ?? index} />
              )
            }
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
