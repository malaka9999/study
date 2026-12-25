import {useEffect, useRef, useState} from 'react';
import type {Subject} from '../types';

interface FullscreenTimerProps {
  open: boolean;
  initialSubjectId?: string;
  autoStart?: boolean;
  subjects: Subject[];
  labels: {
    selectSubject: string;
    start: string;
    pause: string;
    reset: string;
    finishSave: string;
    escHint: string;
  };
  onSaveAndClose: (subjectId: string, durationSeconds: number) => void;
  onCloseWithoutSave: () => void;
}

function formatClock(totalSeconds: number): string {
  const safe = Math.max(0, totalSeconds);
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = safe % 60;
  return [hrs, mins, secs].map((n) => String(n).padStart(2, '0')).join(':');
}

export function FullscreenTimer({
  open,
  initialSubjectId,
  autoStart = false,
  subjects,
  labels,
  onSaveAndClose,
  onCloseWithoutSave,
}: FullscreenTimerProps) {
  const [subjectId, setSubjectId] = useState(initialSubjectId || subjects[0]?.id || '');
  const [elapsed, setElapsed] = useState(0);
  const [running, setRunning] = useState(false);
  const elapsedRef = useRef(0);
  const subjectRef = useRef(subjectId);

  useEffect(() => {
    elapsedRef.current = elapsed;
  }, [elapsed]);

  useEffect(() => {
    subjectRef.current = subjectId;
  }, [subjectId]);

  useEffect(() => {
    if (!open) {
      setRunning(false);
      setElapsed(0);
      return;
    }
    const target =
      initialSubjectId && subjects.some((s) => s.id === initialSubjectId)
        ? initialSubjectId
        : subjects[0]?.id ?? '';
    setSubjectId(target);
    setElapsed(0);
    setRunning(autoStart);
  }, [open, initialSubjectId, autoStart, subjects]);

  useEffect(() => {
    if (!open || !running) return;
    const id = window.setInterval(() => {
      setElapsed((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [open, running]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setRunning(false);
        const seconds = elapsedRef.current;
        setElapsed(0);
        if (seconds > 0) {
          onSaveAndClose(subjectRef.current, seconds);
        } else {
          onCloseWithoutSave();
        }
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [open, onSaveAndClose, onCloseWithoutSave]);

  if (!open) return null;

  const handleReset = () => {
    setRunning(false);
    setElapsed(0);
  };

  const handleFinish = () => {
    setRunning(false);
    const seconds = elapsed;
    setElapsed(0);
    if (seconds > 0) {
      onSaveAndClose(subjectId, seconds);
    } else {
      onCloseWithoutSave();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col items-center justify-between bg-[#FFFFFF] px-8 py-12 text-[#1E293B]"
      role="dialog"
      aria-modal="true"
      aria-label="Fullscreen Focus Timer"
    >
      <div className="h-6" />

      <div className="flex flex-col items-center gap-8">
        <div className="flex items-center gap-3">
          <label htmlFor="fs-subject" className="text-sm font-medium text-[#64748B]">
            {labels.selectSubject}
          </label>
          <select
            id="fs-subject"
            value={subjectId}
            disabled={elapsed > 0 || running}
            onChange={(e) => setSubjectId(e.target.value)}
            className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#1E293B] focus:border-[#2563EB] focus:outline-none disabled:bg-[#F5F8FF] disabled:text-[#64748B]"
          >
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.parent_group ? `${s.parent_group} — ${s.name}` : s.name}
              </option>
            ))}
          </select>
        </div>

        <div className="font-mono text-7xl font-bold tracking-tight text-[#1E293B] tabular-nums sm:text-8xl lg:text-[124px] lg:leading-none">
          {formatClock(elapsed)}
        </div>

        <p className="text-sm text-[#64748B]">
          {running ? 'Studying (paused time is excluded)' : elapsed > 0 ? 'Paused' : 'Ready'}
        </p>

        <div className="flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={() => setRunning(true)}
            disabled={running}
            className="min-w-[120px] rounded-lg bg-[#2563EB] px-6 py-2.5 text-sm font-semibold text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8] disabled:opacity-50"
          >
            {labels.start}
          </button>
          <button
            type="button"
            onClick={() => setRunning(false)}
            disabled={!running}
            className="min-w-[120px] rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-6 py-2.5 text-sm font-medium text-[#1E293B] transition-colors hover:bg-[#EFF6FF] hover:text-[#2563EB] disabled:opacity-50"
          >
            {labels.pause}
          </button>
          <button
            type="button"
            onClick={handleReset}
            className="min-w-[120px] rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-6 py-2.5 text-sm font-medium text-[#1E293B] transition-colors hover:bg-[#EFF6FF] hover:text-[#2563EB]"
          >
            {labels.reset}
          </button>
          <button
            type="button"
            onClick={handleFinish}
            className="min-w-[130px] rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] px-6 py-2.5 text-sm font-medium text-[#2563EB] transition-colors hover:bg-[#DBEAFE]"
          >
            {labels.finishSave}
          </button>
        </div>
      </div>

      <p className="text-xs text-[#64748B]">{labels.escHint}</p>
    </div>
  );
}
