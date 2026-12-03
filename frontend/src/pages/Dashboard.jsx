import React, { useCallback, useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  fetchAnalyticsSummary,
  fetchDeathHeatmap,
  fetchLevels,
} from '../api/client.js';

/**
 * Analytics Dashboard page visualizing KPI cards, level death heatmap,
 * and 14-day player activity trends using Recharts.
 */
export default function Dashboard() {
  const [includeSynthetic, setIncludeSynthetic] = useState(true);
  const [levels, setLevels] = useState([]);
  const [selectedLevelId, setSelectedLevelId] = useState(1);
  const [summary, setSummary] = useState(null);
  const [heatmap, setHeatmap] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadAnalytics = useCallback(async (levelId, synthFlag) => {
    setLoading(true);
    setError('');
    try {
      const [summaryData, heatmapData] = await Promise.all([
        fetchAnalyticsSummary(synthFlag),
        fetchDeathHeatmap(levelId, synthFlag),
      ]);
      setSummary(summaryData);
      setHeatmap(heatmapData);
    } catch (err) {
      console.error('Failed to load analytics:', err);
      setError('Failed to load analytics data. Please verify the backend API is running.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function initLevels() {
      try {
        const lvlList = await fetchLevels();
        if (!cancelled) {
          setLevels(lvlList);
        }
      } catch (err) {
        console.warn('Could not load levels:', err);
      }
    }
    initLevels();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function syncAnalytics() {
      try {
        const [summaryData, heatmapData] = await Promise.all([
          fetchAnalyticsSummary(includeSynthetic),
          fetchDeathHeatmap(selectedLevelId, includeSynthetic),
        ]);
        if (!cancelled) {
          setSummary(summaryData);
          setHeatmap(heatmapData);
          setError('');
        }
      } catch (err) {
        console.error('Failed to load analytics:', err);
        if (!cancelled) {
          setError('Failed to load analytics data. Please verify the backend API is running.');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }
    syncAnalytics();
    return () => {
      cancelled = true;
    };
  }, [selectedLevelId, includeSynthetic]);

  const formatShortDate = (dateStr) => {
    if (!dateStr) return '';
    const parts = dateStr.split('-');
    if (parts.length === 3) {
      return `${parts[1]}/${parts[2]}`;
    }
    return dateStr;
  };

  const dailyChartData = (summary?.runs_per_day || []).map((item) => ({
    ...item,
    shortDate: formatShortDate(item.date),
  }));

  return (
    <div style={pageStyle}>
      <div style={containerStyle}>
        {/* Header & Controls */}
        <div style={headerRowStyle}>
          <div>
            <h1 style={{ margin: 0, color: '#f1c40f', fontSize: '2rem' }}>
              📊 Gameplay Analytics
            </h1>
            <p style={{ margin: '6px 0 0 0', color: '#bdc3c7', fontSize: '0.92rem' }}>
              Telemetry insights, level hazard heatmaps, and 14-day player retention
            </p>
          </div>

          <div style={controlsRowStyle}>
            {levels.length > 0 && (
              <select
                aria-label="Select Level"
                value={selectedLevelId}
                onChange={(e) => {
                  setLoading(true);
                  setSelectedLevelId(Number(e.target.value));
                }}
                style={selectStyle}
              >
                {levels.map((lvl) => (
                  <option key={lvl.id} value={lvl.id}>
                    {lvl.name} ({lvl.difficulty})
                  </option>
                ))}
              </select>
            )}

            {/* Synthetic data toggle */}
            <label style={toggleLabelStyle}>
              <input
                type="checkbox"
                checked={includeSynthetic}
                onChange={(e) => {
                  setLoading(true);
                  setIncludeSynthetic(e.target.checked);
                }}
                style={{ width: '16px', height: '16px', accentColor: '#e67e22', cursor: 'pointer' }}
              />
              <span>Include Synthetic Data</span>
            </label>

            <button
              type="button"
              onClick={() => loadAnalytics(selectedLevelId, includeSynthetic)}
              style={refreshBtnStyle}
            >
              🔄 Refresh
            </button>
          </div>
        </div>

        {/* Error State */}
        {error && (
          <div role="alert" style={errorBannerStyle}>
            <span>{error}</span>
            <button
              type="button"
              onClick={() => loadAnalytics(selectedLevelId, includeSynthetic)}
              style={retryBtnStyle}
            >
              Retry
            </button>
          </div>
        )}

        {/* Loading State */}
        {loading ? (
          <div style={loadingBoxStyle}>
            <div style={{ fontSize: '1.15rem', color: '#f1c40f', marginBottom: '8px' }}>
              Loading telemetry analytics...
            </div>
            <div style={{ color: '#95a5a6', fontSize: '0.9rem' }}>
              Aggregating run metrics and death heatmap buckets
            </div>
          </div>
        ) : (
          summary && (
            <>
              {/* KPI Cards Grid */}
              <div style={kpiGridStyle}>
                <KpiCard
                  title="Total Runs"
                  value={summary.total_runs.toLocaleString()}
                  subtitle={`${summary.completed_runs.toLocaleString()} cleared`}
                  accent="#3498db"
                />
                <KpiCard
                  title="Completion Rate"
                  value={`${summary.completion_rate.toFixed(1)}%`}
                  subtitle={
                    summary.level_completion_rates[0]
                      ? `${summary.level_completion_rates[0].level_name}`
                      : 'All levels'
                  }
                  accent="#2ecc71"
                />
                <KpiCard
                  title="Avg Duration"
                  value={`${summary.avg_duration_sec.toFixed(1)}s`}
                  subtitle="Seconds per run"
                  accent="#f39c12"
                />
                <KpiCard
                  title="Avg Deaths"
                  value={summary.avg_deaths.toFixed(2)}
                  subtitle="Deaths per run"
                  accent="#e74c3c"
                />
                <KpiCard
                  title="Active Users (14d)"
                  value={summary.active_users_14d.toLocaleString()}
                  subtitle="Unique players (last 14 days)"
                  accent="#9b59b6"
                />
              </div>

              {/* Charts Responsive Grid */}
              <div style={chartsGridStyle}>
                {/* Bar Chart: Deaths per Level Section */}
                <div style={chartCardStyle}>
                  <div style={chartHeaderStyle}>
                    <h2 style={chartTitleStyle}>💀 Deaths per Level Section (5-Tile Buckets)</h2>
                    <span style={chartSubtitleStyle}>
                      X-axis shows tile coordinates from start (0) to goal (100)
                    </span>
                  </div>
                  <div style={{ width: '100%', height: '320px' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={heatmap}
                        margin={{ top: 10, right: 16, left: 0, bottom: 20 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#24345a" />
                        <XAxis
                          dataKey="section"
                          stroke="#bdc3c7"
                          tick={{ fill: '#bdc3c7', fontSize: 11 }}
                          angle={-35}
                          textAnchor="end"
                          interval={0}
                          height={50}
                        />
                        <YAxis
                          stroke="#bdc3c7"
                          tick={{ fill: '#bdc3c7', fontSize: 12 }}
                          allowDecimals={false}
                        />
                        <Tooltip
                          contentStyle={tooltipStyle}
                          labelFormatter={(label) => `Tiles ${label}`}
                          formatter={(val) => [`${val} deaths`, 'Deaths']}
                        />
                        <Bar
                          dataKey="death_count"
                          name="Deaths"
                          fill="#e74c3c"
                          radius={[4, 4, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Line Chart: Runs & Daily Active Users per Day */}
                <div style={chartCardStyle}>
                  <div style={chartHeaderStyle}>
                    <h2 style={chartTitleStyle}>📈 Runs & Active Users per Day (Last 14 Days)</h2>
                    <span style={chartSubtitleStyle}>
                      Daily run volume alongside unique active players
                    </span>
                  </div>
                  <div style={{ width: '100%', height: '320px' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={dailyChartData}
                        margin={{ top: 10, right: 16, left: 0, bottom: 20 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#24345a" />
                        <XAxis
                          dataKey="shortDate"
                          stroke="#bdc3c7"
                          tick={{ fill: '#bdc3c7', fontSize: 11 }}
                          height={40}
                        />
                        <YAxis
                          stroke="#bdc3c7"
                          tick={{ fill: '#bdc3c7', fontSize: 12 }}
                          allowDecimals={false}
                        />
                        <Tooltip
                          contentStyle={tooltipStyle}
                          labelFormatter={(label, payload) =>
                            payload?.[0]?.payload?.date ? `Date: ${payload[0].payload.date}` : label
                          }
                        />
                        <Legend wrapperStyle={{ paddingTop: '8px', color: '#ecf0f1' }} />
                        <Line
                          type="monotone"
                          dataKey="runs"
                          name="Total Runs"
                          stroke="#3498db"
                          strokeWidth={2.5}
                          dot={{ r: 3 }}
                          activeDot={{ r: 5 }}
                        />
                        <Line
                          type="monotone"
                          dataKey="completed_runs"
                          name="Completed Runs"
                          stroke="#2ecc71"
                          strokeWidth={2}
                          dot={{ r: 3 }}
                        />
                        <Line
                          type="monotone"
                          dataKey="active_users"
                          name="Daily Active Users"
                          stroke="#f1c40f"
                          strokeWidth={2}
                          strokeDasharray="4 2"
                          dot={{ r: 3 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            </>
          )
        )}
      </div>
    </div>
  );
}

function KpiCard({ title, value, subtitle, accent }) {
  return (
    <div
      style={{
        backgroundColor: '#16213e',
        border: '1px solid #0f3460',
        borderTop: `4px solid ${accent}`,
        borderRadius: '8px',
        padding: '18px 20px',
        boxShadow: '0 6px 18px rgba(0, 0, 0, 0.25)',
      }}
    >
      <div style={{ color: '#95a5a6', fontSize: '0.82rem', textTransform: 'uppercase', letterSpacing: '0.6px' }}>
        {title}
      </div>
      <div style={{ color: '#ffffff', fontSize: '1.9rem', fontWeight: 'bold', margin: '6px 0 4px 0' }}>
        {value}
      </div>
      <div style={{ color: '#bdc3c7', fontSize: '0.82rem' }}>{subtitle}</div>
    </div>
  );
}

const pageStyle = {
  minHeight: 'calc(100vh - 65px)',
  backgroundColor: '#1a1a2e',
  color: '#ffffff',
  padding: '28px 16px',
  display: 'flex',
  justifyContent: 'center',
};

const containerStyle = {
  width: '100%',
  maxWidth: '1180px',
};

const headerRowStyle = {
  display: 'flex',
  justifyContent: 'space-between',
  alignItems: 'center',
  flexWrap: 'wrap',
  gap: '16px',
  marginBottom: '24px',
};

const controlsRowStyle = {
  display: 'flex',
  alignItems: 'center',
  flexWrap: 'wrap',
  gap: '12px',
};

const selectStyle = {
  backgroundColor: '#16213e',
  color: '#ffffff',
  border: '1px solid #0f3460',
  padding: '8px 12px',
  borderRadius: '6px',
  fontSize: '0.9rem',
};

const toggleLabelStyle = {
  display: 'flex',
  alignItems: 'center',
  gap: '8px',
  backgroundColor: '#16213e',
  border: '1px solid #0f3460',
  padding: '8px 14px',
  borderRadius: '6px',
  cursor: 'pointer',
  fontSize: '0.9rem',
  color: '#ecf0f1',
  userSelect: 'none',
};

const refreshBtnStyle = {
  backgroundColor: '#0f3460',
  color: '#ffffff',
  border: 'none',
  padding: '9px 15px',
  borderRadius: '6px',
  cursor: 'pointer',
  fontWeight: 'bold',
  fontSize: '0.9rem',
};

const errorBannerStyle = {
  backgroundColor: '#c0392b',
  color: '#ffffff',
  padding: '12px 18px',
  borderRadius: '6px',
  marginBottom: '20px',
  display: 'flex',
  justifyContent: 'space-between',
  alignItems: 'center',
  gap: '12px',
};

const retryBtnStyle = {
  backgroundColor: '#ffffff',
  color: '#c0392b',
  border: 'none',
  padding: '6px 12px',
  borderRadius: '4px',
  fontWeight: 'bold',
  cursor: 'pointer',
};

const loadingBoxStyle = {
  backgroundColor: '#16213e',
  border: '1px solid #0f3460',
  borderRadius: '8px',
  padding: '60px 24px',
  textAlign: 'center',
};

const kpiGridStyle = {
  display: 'grid',
  gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))',
  gap: '16px',
  marginBottom: '24px',
};

const chartsGridStyle = {
  display: 'grid',
  gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 420px), 1fr))',
  gap: '20px',
};

const chartCardStyle = {
  backgroundColor: '#16213e',
  border: '1px solid #0f3460',
  borderRadius: '8px',
  padding: '20px',
  boxShadow: '0 8px 24px rgba(0, 0, 0, 0.28)',
};

const chartHeaderStyle = {
  marginBottom: '14px',
};

const chartTitleStyle = {
  margin: 0,
  fontSize: '1.15rem',
  color: '#ecf0f1',
};

const chartSubtitleStyle = {
  display: 'block',
  marginTop: '4px',
  fontSize: '0.82rem',
  color: '#95a5a6',
};

const tooltipStyle = {
  backgroundColor: '#0f3460',
  border: '1px solid #3498db',
  borderRadius: '6px',
  color: '#ffffff',
};
