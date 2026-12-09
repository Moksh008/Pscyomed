export const pct = (v: number | null | undefined, digits = 0): string =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : `${(v * 100).toFixed(digits)}%`;

export const num = (v: number | null | undefined, digits = 2): string =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : v.toFixed(digits);

/** The API stores UTC; SQLite drops the offset, so treat offset-less timestamps as UTC. */
export const parseDate = (iso: string): Date =>
  new Date(/^\d{4}-\d{2}-\d{2}T[\d:.]+$/.test(iso) ? `${iso}Z` : iso);

export const dateTime = (iso: string | null | undefined): string => {
  if (!iso) return '—';
  const d = parseDate(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
};

export const date = (iso: string | null | undefined): string => {
  if (!iso) return '—';
  const d = parseDate(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString();
};

export const humanize = (s: string): string =>
  s
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/^\w/, (c) => c.toUpperCase());

/** Minimal RFC 4180 CSV encoder. */
export function toCsv(rows: (string | number | null | undefined)[][]): string {
  const esc = (v: string | number | null | undefined) => {
    const s = v === null || v === undefined ? '' : String(v);
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return '﻿' + rows.map((r) => r.map(esc).join(',')).join('\r\n');
}
