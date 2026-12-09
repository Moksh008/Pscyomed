import React, { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowLeft, ArrowRight, BarChart3, BookOpen, BrainCircuit, CheckCircle2, Compass, Cpu, FileSpreadsheet,
  FileUp, FlaskConical, LayoutDashboard, Layers, PartyPopper, ShieldCheck, Sparkles, UserCheck, X,
} from 'lucide-react';
import { useAuth } from '../lib/auth';
import { cx } from './ui';

/* ------------------------------------------------------------------ content */

type Side = 'right' | 'left' | 'bottom' | 'top';

interface Step {
  /** Matches a `data-tour="..."` attribute. Steps without a target render as a centred card. */
  target?: string;
  side?: Side;
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  body: React.ReactNode;
  tip?: React.ReactNode;
  kind?: 'welcome' | 'finish';
}

const JOURNEY = [
  { icon: FileUp, title: 'Add a questionnaire', text: 'Upload it or use our sample' },
  { icon: Sparkles, title: 'AI suggests versions', text: 'Several drafts for every question' },
  { icon: UserCheck, title: 'Experts decide', text: 'Rate, edit, approve or reject' },
  { icon: BarChart3, title: 'Test with real people', text: 'Check it measures what it should' },
];

const STEPS: Step[] = [
  {
    kind: 'welcome',
    icon: BrainCircuit,
    title: 'Welcome to IndoPsyche Adapt',
    body: (
      <>
        <p>
          Many mental-health questionnaires were written in English, for Western readers. Translating them word for word
          often fails, because people in India describe their feelings in their own words.
        </p>
        <p className="mt-2">
          This platform helps you build a version that <strong className="text-white">feels natural to your audience</strong> but
          still <strong className="text-white">measures the same thing</strong> as the original.
        </p>
      </>
    ),
  },
  {
    target: 'nav-dashboard',
    icon: LayoutDashboard,
    title: 'Your home base',
    body: 'The Dashboard shows all your projects at a glance: how many questions are done, approved or waiting for review.',
  },
  {
    target: 'nav-projects',
    icon: FileSpreadsheet,
    title: 'Start here: create a project',
    body: (
      <>
        A project is <strong className="text-white">one questionnaire you want to adapt</strong>. For example, an anxiety
        checklist turned into Hindi for university students.
      </>
    ),
    tip: 'You can upload a PDF, Word or text file, or add the free GAD-7 sample with one click.',
  },
  {
    target: 'project-tools',
    icon: Layers,
    title: 'Your project toolbox',
    body: (
      <>
        Open a project and two tools appear here:
        <span className="block mt-2"><strong className="text-white">Item Workspace</strong>: the AI writes several versions of each question and scores them. You compare, edit and pick the best.</span>
        <span className="block mt-1.5"><strong className="text-white">Psychometrics</strong>: upload answers from real people to check the new version actually works.</span>
      </>
    ),
  },
  {
    target: 'nav-translator',
    icon: Sparkles,
    title: 'Just want to try it?',
    body: 'Quick Translator lets you paste a few questions and get adapted versions right away. Nothing is saved, so it is a safe place to experiment.',
  },
  {
    target: 'nav-evidence',
    icon: BookOpen,
    title: 'Why did the AI choose that word?',
    body: 'The AI does not guess. It looks up research papers and common local expressions first. The Evidence Explorer lets you browse that library and add your own sources.',
  },
  {
    target: 'nav-experiments',
    icon: FlaskConical,
    title: 'For the curious',
    body: "AI Experiments compares AI models and shows how closely the AI's scores agree with your experts. You can skip this at first.",
  },
  {
    target: 'status',
    side: 'right',
    icon: Cpu,
    title: 'Is the AI ready?',
    body: 'Green dots mean the AI engine is running. If it is off, the app still works with simpler built-in translations.',
  },
  {
    target: 'help',
    side: 'bottom',
    icon: Compass,
    title: 'Need a refresher?',
    body: 'Click here any time to replay this tour.',
  },
  {
    kind: 'finish',
    icon: PartyPopper,
    title: "You're all set!",
    body: (
      <>
        <p>One important thing to remember:</p>
        <p className="mt-2 flex gap-2 p-3 rounded-xl bg-amber-500/10 border border-amber-500/25 text-amber-100/90">
          <ShieldCheck className="w-4 h-4 mt-0.5 shrink-0 text-amber-300" />
          <span>
            AI suggestions are <strong className="text-amber-200">drafts, not final answers</strong>. A human expert should
            always review them, and the questionnaire should be tested with real people before anyone relies on it.
          </span>
        </p>
      </>
    ),
  },
];

/* ------------------------------------------------------------------ context */

interface TourApi {
  start: () => void;
  active: boolean;
}

const TourContext = createContext<TourApi>({ start: () => undefined, active: false });
export const useTour = () => useContext(TourContext);

const storageKey = (userId: number) => `indopsyche.tour.v1.done.${userId}`;

export function TourProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();
  const [index, setIndex] = useState<number | null>(null);

  const start = useCallback(() => setIndex(0), []);

  const finish = useCallback(() => {
    setIndex(null);
    if (user) {
      try { localStorage.setItem(storageKey(user.id), '1'); } catch { /* private mode */ }
    }
  }, [user]);

  // First visit: open the tour automatically on the dashboard.
  useEffect(() => {
    if (!user || location.pathname !== '/') return;
    let seen = true;
    try { seen = localStorage.getItem(storageKey(user.id)) === '1'; } catch { /* ignore */ }
    if (seen) return;
    const t = window.setTimeout(() => setIndex((i) => (i === null ? 0 : i)), 700);
    return () => window.clearTimeout(t);
  }, [user, location.pathname]);

  const value = useMemo(() => ({ start, active: index !== null }), [start, index]);

  return (
    <TourContext.Provider value={value}>
      {children}
      {index !== null && <TourOverlay index={index} setIndex={setIndex} onClose={finish} />}
    </TourContext.Provider>
  );
}

/* ------------------------------------------------------------------ overlay */

const GAP = 16;
const MARGIN = 16;
const PAD = 6;

function visibleRect(target: string | undefined): DOMRect | null {
  if (!target) return null;
  const el = document.querySelector<HTMLElement>(`[data-tour="${target}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0 ? r : null;
}

interface Placement { top: number; left: number; side: Side; arrow: number }

function place(r: DOMRect, w: number, h: number, preferred: Side): Placement {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(v, Math.max(lo, hi)));
  const fits: Record<Side, boolean> = {
    right: r.right + GAP + w <= vw - MARGIN,
    left: r.left - GAP - w >= MARGIN,
    bottom: r.bottom + GAP + h <= vh - MARGIN,
    top: r.top - GAP - h >= MARGIN,
  };
  const order: Side[] = [preferred, 'right', 'bottom', 'top', 'left'];
  const side = order.find((s) => fits[s]) ?? 'bottom';

  if (side === 'right' || side === 'left') {
    const top = clamp(r.top + r.height / 2 - h / 2, MARGIN, vh - h - MARGIN);
    const left = side === 'right' ? r.right + GAP : r.left - GAP - w;
    return { top, left, side, arrow: clamp(r.top + r.height / 2 - top, 20, h - 20) };
  }
  const left = clamp(r.left + r.width / 2 - w / 2, MARGIN, vw - w - MARGIN);
  const top = side === 'bottom' ? r.bottom + GAP : r.top - GAP - h;
  return { top, left, side, arrow: clamp(r.left + r.width / 2 - left, 20, w - 20) };
}

function TourOverlay({ index, setIndex, onClose }: {
  index: number;
  setIndex: React.Dispatch<React.SetStateAction<number | null>>;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const step = STEPS[index];
  const total = STEPS.length;
  const isFirst = index === 0;
  const isLast = index === total - 1;

  const cardRef = useRef<HTMLDivElement>(null);
  const primaryRef = useRef<HTMLButtonElement>(null);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [size, setSize] = useState({ w: 360, h: 240 });

  const next = useCallback(() => setIndex((i) => (i === null ? null : Math.min(i + 1, total - 1))), [setIndex, total]);
  const back = useCallback(() => setIndex((i) => (i === null ? null : Math.max(i - 1, 0))), [setIndex]);

  // Track the highlighted element through scrolling, resizing and layout changes.
  useLayoutEffect(() => {
    const el = step.target ? document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`) : null;
    if (el && el.getBoundingClientRect().width > 0) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    const update = () => setRect(visibleRect(step.target));
    update();
    window.addEventListener('resize', update);
    window.addEventListener('scroll', update, true);
    const ro = el ? new ResizeObserver(update) : null;
    if (el && ro) ro.observe(el);
    return () => {
      window.removeEventListener('resize', update);
      window.removeEventListener('scroll', update, true);
      ro?.disconnect();
    };
  }, [step.target]);

  useLayoutEffect(() => {
    const c = cardRef.current;
    if (!c) return;
    const measure = () => setSize((s) => (s.w === c.offsetWidth && s.h === c.offsetHeight ? s : { w: c.offsetWidth, h: c.offsetHeight }));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(c);
    return () => ro.disconnect();
  }, [index]);

  useEffect(() => { primaryRef.current?.focus({ preventScroll: true }); }, [index]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      else if (e.key === 'ArrowRight' && !isLast) next();
      else if (e.key === 'ArrowLeft' && !isFirst) back();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, next, back, isFirst, isLast]);

  const go = (to: string) => { onClose(); navigate(to); };

  const spotlight = rect && !step.kind;
  const placement = spotlight ? place(rect, size.w, size.h, step.side ?? 'right') : null;
  const Icon = step.icon;

  return (
    <div className="fixed inset-0 z-[100]" role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-body">
      {/* Backdrop: a dimmed cut-out around the target, or a blurred full screen for the intro/outro. */}
      {spotlight ? (
        <>
          <div className="absolute inset-0" />
          <div
            className="absolute rounded-xl pointer-events-none transition-all duration-300 ease-out tour-spotlight"
            style={{ top: rect.top - PAD, left: rect.left - PAD, width: rect.width + PAD * 2, height: rect.height + PAD * 2 }}
          />
        </>
      ) : (
        <div className="absolute inset-0 bg-[#05080F]/80 backdrop-blur-sm motion-safe:animate-[tour-fade_.25s_ease-out]" />
      )}

      <div className={placement ? 'contents' : 'absolute inset-0 flex items-center justify-center p-4 overflow-y-auto'}>
      <div
        ref={cardRef}
        key={index}
        className={cx(
          'rounded-2xl border border-indigo-400/20 bg-[#121A2B]/95 backdrop-blur-xl text-gray-300',
          'shadow-2xl shadow-black/60 motion-safe:animate-[tour-pop_.28s_cubic-bezier(.2,.9,.3,1.2)]',
          placement ? 'absolute' : 'relative my-auto',
          step.kind ? 'w-[min(560px,calc(100vw-32px))]' : 'w-[min(360px,calc(100vw-32px))]',
        )}
        style={placement ? { top: placement.top, left: placement.left } : undefined}
      >
        {placement && <Arrow side={placement.side} offset={placement.arrow} />}

        <button onClick={onClose} aria-label="Close tour" className="absolute top-3 right-3 p-1.5 rounded-lg text-gray-500 hover:text-white hover:bg-white/5">
          <X className="w-4 h-4" />
        </button>

        {step.kind ? (
          <div className="px-6 pt-8 pb-6 sm:px-8">
            <div className="mx-auto w-14 h-14 rounded-2xl bg-gradient-to-tr from-indigo-600 to-purple-600 flex items-center justify-center text-white shadow-lg shadow-indigo-600/30">
              <Icon className="w-7 h-7" />
            </div>
            <h2 id="tour-title" className="mt-4 text-center text-2xl font-bold text-white tracking-tight">{step.title}</h2>
            <div id="tour-body" className="mt-3 text-sm leading-relaxed text-gray-300">{step.body}</div>

            {step.kind === 'welcome' && <Journey />}

            {step.kind === 'welcome' ? (
              <div className="mt-6 flex flex-col-reverse sm:flex-row items-center justify-between gap-3">
                <button onClick={onClose} className="text-xs text-gray-500 hover:text-gray-300">I'll explore on my own</button>
                <button ref={primaryRef} onClick={next} className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-lg shadow-indigo-600/25 hover:brightness-110 outline-none focus-visible:ring-2 focus-visible:ring-indigo-300/60 focus-visible:ring-offset-2 focus-visible:ring-offset-[#121A2B]">
                  Show me around <span className="text-indigo-200/80 font-normal">· 1 min</span> <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <>
                <div className="mt-6 grid sm:grid-cols-2 gap-3">
                  <button ref={primaryRef} onClick={() => go('/projects')} className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-lg shadow-indigo-600/25 hover:brightness-110 outline-none focus-visible:ring-2 focus-visible:ring-indigo-300/60 focus-visible:ring-offset-2 focus-visible:ring-offset-[#121A2B]">
                    <FileSpreadsheet className="w-4 h-4" /> Create my first project
                  </button>
                  <button onClick={() => go('/custom-translator')} className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-gray-800 text-gray-200 border border-gray-700 hover:bg-gray-700">
                    <Sparkles className="w-4 h-4" /> Try Quick Translator
                  </button>
                </div>
                <div className="mt-4 flex items-center justify-between">
                  <button onClick={back} className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-gray-300"><ArrowLeft className="w-3.5 h-3.5" /> Back</button>
                  <button onClick={onClose} className="text-xs text-gray-500 hover:text-gray-300">Explore on my own</button>
                </div>
              </>
            )}
          </div>
        ) : (
          <div className="p-5">
            <div className="flex items-center gap-3 pr-6">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-600/90 to-purple-600/90 flex items-center justify-center text-white shrink-0">
                <Icon className="w-[18px] h-[18px]" />
              </div>
              <div className="min-w-0">
                <p className="text-[10px] font-bold uppercase tracking-wider text-indigo-300/80">Step {index} of {total - 2}</p>
                <h2 id="tour-title" className="text-base font-bold text-white leading-snug">{step.title}</h2>
              </div>
            </div>
            <div id="tour-body" className="mt-3 text-sm leading-relaxed">{step.body}</div>
            {step.tip && (
              <p className="mt-3 flex gap-2 text-xs text-indigo-200/90 bg-indigo-500/10 border border-indigo-500/20 rounded-lg p-2.5">
                <CheckCircle2 className="w-3.5 h-3.5 mt-px shrink-0 text-indigo-300" /> <span>{step.tip}</span>
              </p>
            )}
            {!rect && step.target && (
              <p className="mt-3 text-[11px] text-gray-500">Open the menu (☰) at the top left to find this.</p>
            )}

            <div className="mt-5 flex items-center justify-between gap-3">
              <Dots index={index} total={total} />
              <div className="flex items-center gap-2">
                <button onClick={back} className="px-3 py-2 rounded-lg text-xs font-semibold text-gray-400 hover:text-white hover:bg-white/5">Back</button>
                <button ref={primaryRef} onClick={next} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold bg-gradient-to-r from-indigo-600 to-purple-600 text-white hover:brightness-110 outline-none focus-visible:ring-2 focus-visible:ring-indigo-300/60 focus-visible:ring-offset-2 focus-visible:ring-offset-[#121A2B]">
                  Next <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
      </div>
    </div>
  );
}

function Journey() {
  return (
    <ol className="mt-6 grid grid-cols-2 sm:grid-cols-4 gap-2.5">
      {JOURNEY.map((j, i) => {
        const I = j.icon;
        return (
          <li
            key={j.title}
            className="relative p-3 rounded-xl bg-gray-900/70 border border-gray-800 text-center motion-safe:animate-[tour-rise_.4s_ease-out_both]"
            style={{ animationDelay: `${120 + i * 90}ms` }}
          >
            <span className="absolute top-2 left-2.5 text-[10px] font-bold text-gray-600">{i + 1}</span>
            <div className="mx-auto w-9 h-9 rounded-full bg-indigo-500/15 text-indigo-300 flex items-center justify-center">
              <I className="w-4 h-4" />
            </div>
            <p className="mt-2 text-xs font-semibold text-white leading-tight">{j.title}</p>
            <p className="mt-1 text-[11px] text-gray-500 leading-snug">{j.text}</p>
          </li>
        );
      })}
    </ol>
  );
}

function Dots({ index, total }: { index: number; total: number }) {
  // Only the spotlight steps get dots; the welcome and finish screens are bookends.
  return (
    <div className="flex items-center gap-1" aria-hidden>
      {Array.from({ length: total - 2 }, (_, i) => i + 1).map((i) => (
        <span key={i} className={cx('h-1.5 rounded-full transition-all duration-300', i === index ? 'w-5 bg-indigo-400' : i < index ? 'w-1.5 bg-indigo-400/50' : 'w-1.5 bg-gray-700')} />
      ))}
    </div>
  );
}

function Arrow({ side, offset }: { side: Side; offset: number }) {
  const base = 'absolute w-3 h-3 rotate-45 bg-[#121A2B] border-indigo-400/20';
  const style: React.CSSProperties =
    side === 'right' ? { left: -6.5, top: offset - 6 }
      : side === 'left' ? { right: -6.5, top: offset - 6 }
        : side === 'bottom' ? { top: -6.5, left: offset - 6 }
          : { bottom: -6.5, left: offset - 6 };
  const borders = { right: 'border-l border-b', left: 'border-r border-t', bottom: 'border-l border-t', top: 'border-r border-b' }[side];
  return <span className={cx(base, borders)} style={style} aria-hidden />;
}
