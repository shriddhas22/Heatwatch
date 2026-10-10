'use client';

import { useEffect, useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type DailyRecord = {
  date: string;
  temperature_max: number | null;
  temperature_min: number | null;
  temperature_mean: number | null;
};

type HistoricalResponse = {
  location: {
    latitude: number;
    longitude: number;
  };
  start_date: string;
  end_date: string;
  daily: DailyRecord[];
};

function formatDateLabel(dateText: string): string {
  return new Date(`${dateText}T00:00:00`).toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
  });
}

export default function HistoricalWeatherChart() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<DailyRecord[]>([]);

  useEffect(() => {
    const end = new Date();
    const start = new Date();
    start.setDate(end.getDate() - 29);

    const startDate = start.toISOString().slice(0, 10);
    const endDate = end.toISOString().slice(0, 10);
    const url = `${API}/weather/historical?latitude=19.0760&longitude=72.8777&start_date=${startDate}&end_date=${endDate}`;

    fetch(url)
      .then(async (response) => {
        if (!response.ok) {
          throw new Error('Unable to load historical data.');
        }
        const payload = (await response.json()) as HistoricalResponse;
        setData(payload.daily ?? []);
      })
      .catch(() => setError('Unable to load historical weather data.'))
      .finally(() => setLoading(false));
  }, []);

  const option = useMemo(() => {
    if (!data.length) {
      return {};
    }

    const dates = data.map((entry) => formatDateLabel(entry.date));
    const means = data.map((entry) => entry.temperature_mean ?? null);
    const mins = data.map((entry) => entry.temperature_min ?? null);
    const maxes = data.map((entry) => entry.temperature_max ?? null);

    return {
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#0f2432',
        textStyle: { color: '#f3f7f6' },
        formatter: (params: any[]) => {
          const point = params[0];
          const date = point?.axisValue ?? '';
          const rows = params
            .filter((entry) => entry.value !== null)
            .map((entry) => `${entry.seriesName}: ${Number(entry.value).toFixed(1)}°C`)
            .join('<br/>');
          return `${date}<br/>${rows}`;
        },
      },
      legend: {
        bottom: 0,
        textStyle: { color: '#3c5863', fontSize: 11 },
      },
      grid: {
        left: 42,
        right: 16,
        top: 20,
        bottom: 34,
      },
      xAxis: {
        type: 'category',
        data: dates,
        axisLabel: {
          color: '#5e7380',
          fontSize: 10,
          interval: Math.ceil(dates.length / 8),
        },
        axisLine: { lineStyle: { color: '#dfe8e9' } },
      },
      yAxis: {
        type: 'value',
        name: 'Temperature (°C)',
        nameTextStyle: { color: '#5e7380', fontSize: 11 },
        axisLabel: { color: '#5e7380', fontSize: 10 },
        splitLine: { lineStyle: { color: '#edf2f4' } },
      },
      series: [
        {
          name: 'Max',
          type: 'line',
          smooth: true,
          symbol: 'circle',
          symbolSize: 4,
          data: maxes,
          lineStyle: { color: '#d9584f', width: 2 },
          itemStyle: { color: '#d9584f' },
        },
        {
          name: 'Mean',
          type: 'line',
          smooth: true,
          symbol: 'circle',
          symbolSize: 4,
          data: means,
          lineStyle: { color: '#2b7aaf', width: 2.5 },
          itemStyle: { color: '#2b7aaf' },
        },
        {
          name: 'Min',
          type: 'line',
          smooth: true,
          lineStyle: { color: '#85a5b0', width: 1.8, type: 'dashed' },
          symbol: 'circle',
          symbolSize: 3,
          data: mins,
          itemStyle: { color: '#85a5b0' },
        },
      ],
    };
  }, [data]);

  if (loading) {
    return <div className="historical-weather-status">Loading historical weather data...</div>;
  }

  if (error) {
    return <div className="historical-weather-status error">Unable to load historical weather data.</div>;
  }

  if (!data.length) {
    return <div className="historical-weather-status">No historical weather data available.</div>;
  }

  return (
    <div style={{ width: '100%', height: 260 }}>
      <ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge lazyUpdate />
    </div>
  );
}
