import React from 'react';
import { Activity, Cpu } from 'lucide-react';
import { api, type Health } from '../lib/api';
import { useAsync } from '../lib/hooks';
import { Card, ErrorBox, Loading, Notice, cx } from './ui';

export const isOfflineProvider = (h: Health) => h.llm_provider.startsWith('offline');

function OfflineHint() {
  return (
    <Notice tone="warning">
      Running in offline template mode. Start Ollama (<code className="font-mono">ollama serve</code>,{' '}
      <code className="font-mono">ollama pull gemma3:4b</code>) for AI adaptation of any item; offline mode only covers GAD-7/PHQ-9 templates.
    </Notice>
  );
}

function ollamaLabel(h: Health): { text: string; ok: boolean | null } {
  const o = h.ollama;
  if (!o) return { text: 'not configured', ok: null };
  if (!o.reachable) return { text: `unreachable at ${o.url}`, ok: false };
  if (o.model_available === false) return { text: `reachable · model ${o.model} not pulled`, ok: false };
  return { text: `reachable · ${o.model}`, ok: true };
}

function Tile({ label, value, tone }: { label: string; value: React.ReactNode; tone?: boolean | null }) {
  return (
    <div className="p-3 rounded-xl bg-gray-900/60 border border-gray-800">
      <p className="text-gray-500">{label}</p>
      <p className={cx('font-semibold break-all', tone === false ? 'text-rose-300' : tone === true ? 'text-emerald-300' : 'text-white')}>{value}</p>
    </div>
  );
}

/** Full system status card (dashboard). */
export function SystemStatusCard() {
  const health = useAsync(() => api.health(), []);
  const h = health.data;
  const ol = h ? ollamaLabel(h) : null;
  return (
    <Card
      title="System status"
      icon={<Activity className="w-4 h-4 text-indigo-400" />}
      actions={h && <button onClick={() => void health.reload()} className="text-xs text-indigo-400 hover:underline">Refresh</button>}
    >
      {health.error ? (
        <ErrorBox error={health.error} onRetry={health.reload} />
      ) : !h ? (
        <Loading />
      ) : (
        <div className="space-y-3">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
            <Tile label="API" value={`${h.status} · v${h.version}`} tone={h.status === 'ok' ? null : false} />
            <Tile label="Database" value={h.database} tone={h.database === 'ok' ? null : false} />
            <Tile label="Local LLM" value={h.llm_provider} tone={isOfflineProvider(h) ? false : null} />
            <Tile label="Ollama" value={ol!.text} tone={ol!.ok} />
            <Tile label="MT translator" value={h.translator && h.translator !== 'none' ? h.translator : 'none'} tone={h.translator && h.translator !== 'none' ? null : false} />
            <Tile label="Embeddings" value={h.embeddings ?? 'disabled (BM25 only)'} />
            <Tile label="Knowledge base" value={`${h.kb_documents} documents`} />
            <Tile label="Registration" value={h.registration_open ? 'open' : 'closed'} />
          </div>
          {isOfflineProvider(h) && <OfflineHint />}
          {!isOfflineProvider(h) && ol?.ok === false && (
            <Notice tone="warning">
              Ollama is not ready ({ol.text}). Run <code className="font-mono">ollama serve</code> and{' '}
              <code className="font-mono">ollama pull {h.ollama?.model ?? 'gemma3:4b'}</code>.
            </Notice>
          )}
          <p className="text-[11px] text-gray-500">All models run locally and free of charge: LLM via Ollama, machine translation via IndicTrans2 / Opus-MT, multilingual embeddings for retrieval.</p>
        </div>
      )}
    </Card>
  );
}

/** Compact status for the sidebar footer. */
export function SystemStatusCompact() {
  const health = useAsync(() => api.health(), []);
  const h = health.data;
  if (health.error) return <p className="text-[11px] text-rose-300 px-1">API unreachable</p>;
  if (!h) return null;
  const offline = isOfflineProvider(h);
  const ol = ollamaLabel(h);
  const dot = (ok: boolean | null) => (
    <span className={cx('inline-block w-1.5 h-1.5 rounded-full shrink-0', ok === false ? 'bg-rose-400' : ok === true ? 'bg-emerald-400' : 'bg-gray-500')} />
  );
  return (
    <div className="p-3 rounded-xl bg-gray-900/50 border border-gray-800 text-[11px] text-gray-400 space-y-1">
      <p className="font-semibold text-gray-300 flex items-center gap-1.5"><Cpu className="w-3.5 h-3.5 text-indigo-400" /> Local AI</p>
      <p className="flex items-center gap-1.5 min-w-0" title={h.llm_provider}>{dot(!offline)}<span className="truncate">LLM: {h.llm_provider}</span></p>
      {h.ollama && <p className="flex items-center gap-1.5 min-w-0" title={ol.text}>{dot(ol.ok)}<span className="truncate">Ollama: {ol.text}</span></p>}
      <p className="flex items-center gap-1.5 min-w-0" title={h.translator ?? 'none'}>{dot(!!h.translator && h.translator !== 'none' ? true : null)}<span className="truncate">MT: {h.translator || 'none'}</span></p>
      <p className="flex items-center gap-1.5 min-w-0" title={h.embeddings ?? 'disabled'}>{dot(h.embeddings ? true : null)}<span className="truncate">Embeddings: {h.embeddings ?? 'off'}</span></p>
      {offline && <p className="text-amber-300/90 pt-1">Offline templates only (GAD-7/PHQ-9). Start Ollama for full AI adaptation — see Dashboard.</p>}
    </div>
  );
}
