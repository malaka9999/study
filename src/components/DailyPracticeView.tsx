import {useMemo, useState} from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  Plus,
  Sparkles,
  Trash2,
} from 'lucide-react';
import {addDaysIso, makeId, todayIso} from '../storage';
import {PAST_PAPER_YEARS, type AppStoreState, type DailyPracticeItem, type PracticeQuestion} from '../types';
import {computePracticeAnalysis, getSubjectVisual} from '../utils/gamification';

interface DailyPracticeViewProps {
  state: AppStoreState;
  onApplyState: (updater: (prev: AppStoreState) => AppStoreState) => void;
  onOpenPapers: () => void;
}

export function DailyPracticeView({state, onApplyState, onOpenPapers}: DailyPracticeViewProps) {
  const isDark = state.settings.theme === 'dark';
  const [selectedDate, setSelectedDate] = useState(todayIso());
  const [target, setTarget] = useState(state.settings.daily_question_target || 15);
  const [distPure, setDistPure] = useState(state.settings.daily_dist_pure ?? 3);
  const [distApplied, setDistApplied] = useState(state.settings.daily_dist_applied ?? 3);
  const [distPhysics, setDistPhysics] = useState(state.settings.daily_dist_physics ?? 5);
  const [distIct, setDistIct] = useState(state.settings.daily_dist_ict ?? 4);
  const [notice, setNotice] = useState('');
  const [revealedIds, setRevealedIds] = useState<Set<string>>(() => new Set());

  const [pickSubject, setPickSubject] = useState('subj-pure-math');
  const [pickYear, setPickYear] = useState(2024);
  const [pickQid, setPickQid] = useState('');

  const qById = useMemo(() => {
    const map = new Map<string, PracticeQuestion>();
    for (const q of state.practice_questions) map.set(q.id, q);
    return map;
  }, [state.practice_questions]);

  const dayItems = useMemo(() => {
    return state.daily_practice_items
      .filter((i) => i.practice_date === selectedDate)
      .sort((a, b) => a.sort_order - b.sort_order)
      .map((item) => ({item, q: qById.get(item.question_id)}))
      .filter((row): row is {item: DailyPracticeItem; q: PracticeQuestion} => Boolean(row.q));
  }, [state.daily_practice_items, selectedDate, qById]);

  const completedCount = dayItems.filter((r) => r.item.is_completed).length;
  const denom = Math.max(dayItems.length, state.settings.daily_question_target || 15);
  const remaining = Math.max(0, denom - completedCount);
  const pct = denom > 0 ? Math.min(100, Math.round((completedCount / denom) * 100)) : 0;

  const analysis = useMemo(
    () => computePracticeAnalysis(state, selectedDate),
    [state, selectedDate],
  );

  const pickerOptions = useMemo(
    () =>
      state.practice_questions
        .filter((q) => q.subject_id === pickSubject && q.year === pickYear)
        .sort((a, b) => a.question_number - b.question_number),
    [state.practice_questions, pickSubject, pickYear],
  );

  const historyDates = useMemo(() => {
    const map = new Map<string, {done: number; total: number}>();
    for (const i of state.daily_practice_items) {
      const b = map.get(i.practice_date) ?? {done: 0, total: 0};
      b.total += 1;
      if (i.is_completed) b.done += 1;
      map.set(i.practice_date, b);
    }
    return Array.from(map.entries())
      .sort((a, b) => b[0].localeCompare(a[0]))
      .slice(0, 10);
  }, [state.daily_practice_items]);

  const saveSettingsOnly = () => {
    onApplyState((prev) => ({
      ...prev,
      settings: {
        ...prev.settings,
        daily_question_target: Math.max(1, target),
        daily_dist_pure: Math.max(0, distPure),
        daily_dist_applied: Math.max(0, distApplied),
        daily_dist_physics: Math.max(0, distPhysics),
        daily_dist_ict: Math.max(0, distIct),
      },
    }));
    setNotice(`Saved daily target (${target}) and subject distribution.`);
  };

  const handleGenerateSmart = () => {
    const dist: Record<string, number> = {
      'subj-pure-math': Math.max(0, distPure),
      'subj-applied-math': Math.max(0, distApplied),
      'subj-physics': Math.max(0, distPhysics),
      'subj-ict': Math.max(0, distIct),
    };
    const totalQuota = Object.values(dist).reduce((a, b) => a + b, 0);
    if (totalQuota <= 0) {
      setNotice('Set at least 1 question across the subjects.');
      return;
    }

    let added = 0;
    onApplyState((prev) => {
      const existingQids = new Set(
        prev.daily_practice_items
          .filter((i) => i.practice_date === selectedDate)
          .map((i) => i.question_id),
      );
      let nextOrder =
        prev.daily_practice_items
          .filter((i) => i.practice_date === selectedDate)
          .reduce((m, i) => Math.max(m, i.sort_order), 0) + 1;

      const created: DailyPracticeItem[] = [];

      for (const [sid, quota] of Object.entries(dist)) {
        if (quota <= 0) continue;
        // Round-robin across available years (most recent first) without duplicates
        const byYear = new Map<number, PracticeQuestion[]>();
        const candidates = prev.practice_questions
          .filter((q) => q.subject_id === sid && !q.is_completed && !existingQids.has(q.id))
          .sort((a, b) => b.year - a.year || a.question_number - b.question_number);
        for (const q of candidates) {
          const arr = byYear.get(q.year) ?? [];
          arr.push(q);
          byYear.set(q.year, arr);
        }
        let years = Array.from(byYear.keys()).sort((a, b) => b - a);
        const chosen: PracticeQuestion[] = [];
        while (chosen.length < quota && years.length > 0) {
          const nextYears: number[] = [];
          for (const yr of years) {
            if (chosen.length >= quota) break;
            const bucket = byYear.get(yr);
            if (bucket && bucket.length > 0) {
              chosen.push(bucket.shift()!);
            }
            if (bucket && bucket.length > 0) {
              nextYears.push(yr);
            }
          }
          years = nextYears;
        }
        for (const q of chosen) {
          created.push({
            id: makeId('dpi'),
            practice_date: selectedDate,
            question_id: q.id,
            subject_id: sid,
            sort_order: nextOrder++,
            is_completed: false,
            completed_at: null,
          });
          existingQids.add(q.id);
          added += 1;
        }
      }

      return {
        ...prev,
        daily_practice_items: [...prev.daily_practice_items, ...created],
        settings: {
          ...prev.settings,
          daily_question_target: Math.max(1, target),
          daily_dist_pure: Math.max(0, distPure),
          daily_dist_applied: Math.max(0, distApplied),
          daily_dist_physics: Math.max(0, distPhysics),
          daily_dist_ict: Math.max(0, distIct),
        },
      };
    });

    setNotice(
      added > 0
        ? `Added ${added} question(s) spread across your selected subjects & years.`
        : 'No uncompleted question slots found yet. Go to Papers → Past Paper Practice to initialize year slots first.',
    );
  };

  const handleAddSingle = () => {
    const targetQid = pickQid || pickerOptions[0]?.id;
    if (!targetQid) {
      setNotice('Initialize slots in Papers → Past Paper Practice first.');
      return;
    }
    const q = qById.get(targetQid);
    if (!q) return;
    if (dayItems.some((r) => r.q.id === targetQid)) {
      setNotice('That question is already on this day’s checklist.');
      return;
    }
    onApplyState((prev) => ({
      ...prev,
      daily_practice_items: [
        ...prev.daily_practice_items,
        {
          id: makeId('dpi'),
          practice_date: selectedDate,
          question_id: q.id,
          subject_id: q.subject_id,
          sort_order: dayItems.length + 1,
          is_completed: q.is_completed,
          completed_at: q.completed_at,
        },
      ],
    }));
    setNotice('Added question to checklist.');
  };

  const handleToggleItem = (item: DailyPracticeItem, q: PracticeQuestion) => {
    const nextDone = !item.is_completed;
    const nowIso = new Date().toISOString();
    onApplyState((prev) => ({
      ...prev,
      daily_practice_items: prev.daily_practice_items.map((i) =>
        i.id === item.id ? {...i, is_completed: nextDone, completed_at: nextDone ? nowIso : null} : i,
      ),
      practice_questions: prev.practice_questions.map((qq) =>
        qq.id === q.id ? {...qq, is_completed: nextDone, completed_at: nextDone ? nowIso : null} : qq,
      ),
      practice_history: nextDone
        ? [
            ...prev.practice_history.filter((h) => h.question_id !== q.id),
            {
              id: makeId('ph'),
              question_id: q.id,
              subject_id: q.subject_id,
              year: q.year,
              question_type: q.question_type,
              event_date: selectedDate,
              completed_at: nowIso,
            },
          ]
        : prev.practice_history.filter((h) => h.question_id !== q.id),
    }));
  };

  const handleRemoveItem = (itemId: string) => {
    onApplyState((prev) => ({
      ...prev,
      daily_practice_items: prev.daily_practice_items.filter((i) => i.id !== itemId),
    }));
  };

  const handlePickMcq = (qid: string, choice: string) => {
    onApplyState((prev) => ({
      ...prev,
      practice_questions: prev.practice_questions.map((q) =>
        q.id === qid ? {...q, selected_answer: choice} : q,
      ),
    }));
  };

  const totalDist = distPure + distApplied + distPhysics + distIct;

  return (
    <div className="space-y-5">
      {/* Header + Date Navigator */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">Daily Question Practice</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Build your daily checklist across all four subjects. Progress saves automatically.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSelectedDate((d) => addDaysIso(d, -1))}
            className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-2 hover:bg-[#EFF6FF]"
            aria-label="Previous day"
          >
            <ChevronLeft className="h-4 w-4 text-[#2563EB]" />
          </button>
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-sm font-semibold tabular-nums"
          />
          <button
            type="button"
            onClick={() => setSelectedDate(todayIso())}
            className="rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] px-3 py-1.5 text-xs font-bold text-[#2563EB]"
          >
            Today
          </button>
          <button
            type="button"
            onClick={() => setSelectedDate((d) => addDaysIso(d, 1))}
            className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-2 hover:bg-[#EFF6FF]"
            aria-label="Next day"
          >
            <ChevronRight className="h-4 w-4 text-[#2563EB]" />
          </button>
        </div>
      </div>

      {notice && (
        <div className="rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] px-4 py-2.5 text-sm font-medium text-[#1E293B]">
          {notice}
        </div>
      )}

      {/* Progress Overview Card */}
      <div className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[#1E293B] tabular-nums">
            {completedCount} / {denom} Completed · {selectedDate}
          </h2>
          <span className="text-sm font-semibold text-[#64748B]">
            {remaining > 0 ? `${remaining} remaining` : 'Daily target reached!'}
          </span>
        </div>
        <div className="h-3.5 w-full overflow-hidden rounded-full bg-[#EFF6FF]">
          <div
            className="h-full rounded-full transition-all duration-500"
            style={{width: `${pct}%`, backgroundColor: pct >= 100 ? '#22C55E' : '#2563EB'}}
          />
        </div>
        <div className="flex flex-wrap gap-2 pt-1">
          {state.subjects.slice(0, 4).map((s) => {
            const vis = getSubjectVisual(s.id, s.name, isDark);
            const subItems = dayItems.filter((r) => r.q.subject_id === s.id);
            const subDone = subItems.filter((r) => r.item.is_completed).length;
            return (
              <span
                key={s.id}
                className="rounded-lg px-2.5 py-1 text-xs font-bold tabular-nums"
                style={{
                  backgroundColor: vis.soft,
                  color: vis.text,
                  border: `1px solid ${vis.border}`,
                }}
              >
                {vis.short}: {subDone}/{subItems.length}
              </span>
            );
          })}
        </div>
      </div>

      {/* Practice Analysis Card — Completed vs Remaining by Subject & Year */}
      <div className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-[#1E293B]">
              Practice Analysis — Completed &amp; Remaining by Year
            </h2>
            <p className="text-xs text-[#64748B]">
              See how much of each past paper you finished and which question numbers are still remaining.
            </p>
          </div>
          <span className="rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] px-3 py-1 text-xs font-bold text-[#2563EB] tabular-nums">
            {analysis.totals.completed} done · {analysis.totals.remaining} remaining ({analysis.totals.pct}%)
          </span>
        </div>

        {/* Subject-wise summary cards */}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {analysis.bySubject.map((sRow) => {
            const vis = getSubjectVisual(sRow.subjectId, sRow.short, isDark);
            return (
              <div
                key={sRow.subjectId}
                className="rounded-xl p-3"
                style={{backgroundColor: vis.soft, border: `1px solid ${vis.border}`}}
              >
                <div className="flex items-center justify-between text-xs font-bold" style={{color: vis.text}}>
                  <span>{sRow.short}</span>
                  <span className="tabular-nums">{sRow.pct}%</span>
                </div>
                <div className="mt-1 text-xs font-semibold tabular-nums" style={{color: vis.text}}>
                  {sRow.completed} / {sRow.total} done · {sRow.remaining} left
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/70">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{width: `${sRow.pct}%`, backgroundColor: vis.color}}
                  />
                </div>
              </div>
            );
          })}
        </div>

        {/* Year-wise paper breakdown */}
        {analysis.byPaperYear.length === 0 ? (
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-4 text-xs text-[#64748B]">
            No past-paper questions tracked yet. Tick numbered boxes inside{' '}
            <button type="button" onClick={onOpenPapers} className="font-bold text-[#2563EB] hover:underline">
              Papers Library → Past Paper Practice
            </button>{' '}
            to see year-wise completion and remaining question numbers here.
          </div>
        ) : (
          <div className="space-y-2.5">
            {analysis.byPaperYear.map((row) => {
              const vis = getSubjectVisual(row.subjectId, row.subjectName, isDark);
              const remPreview = row.remainingNumbers.slice(0, 14).map((n) => `Q${n}`).join(', ');
              const remExtra = row.remainingNumbers.length - 14;
              return (
                <div
                  key={row.key}
                  className="rounded-xl border p-3.5 space-y-2"
                  style={{
                    borderColor: vis.border,
                    borderLeftWidth: 4,
                    borderLeftColor: vis.color,
                    backgroundColor: isDark ? '#1F2937' : '#F8FAFC',
                  }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-bold" style={{color: vis.text}}>
                        {row.subjectName} · {row.year} · {row.questionType.toUpperCase()}
                      </span>
                      {row.inSelectedDate && (
                        <span className="rounded-md bg-[#2563EB] px-2 py-0.5 text-[10px] font-bold text-[#FFFFFF]">
                          Selected Day
                        </span>
                      )}
                    </div>
                    <span className="text-xs font-bold text-[#1E293B] tabular-nums">
                      {row.completedCount} / {row.targetCount} done ({row.pct}%) · {row.remainingCount} remaining
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{width: `${row.pct}%`, backgroundColor: row.pct >= 100 ? '#22C55E' : vis.color}}
                    />
                  </div>
                  <p className="text-[11px] text-[#64748B]">
                    {row.remainingNumbers.length > 0 ? (
                      <>
                        <span className="font-semibold text-[#1E293B]">Remaining:</span> {remPreview}
                        {remExtra > 0 ? ` (+${remExtra} more)` : ''}
                      </>
                    ) : (
                      <span className="font-semibold text-[#15803D]">All questions completed for this year!</span>
                    )}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Smart Daily Distribution Card */}
      <div className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-[#1E293B]">Smart Daily Question Selection</h2>
          <span className="rounded-lg bg-[#EFF6FF] px-2.5 py-1 text-xs font-bold text-[#2563EB] tabular-nums">
            Distribution Total: {totalDist}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div>
            <label className="block text-[11px] font-bold text-[#64748B]">Daily Target</label>
            <input
              type="number"
              min={1}
              max={100}
              value={target}
              onChange={(e) => setTarget(Number(e.target.value))}
              className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-1.5 text-sm font-bold tabular-nums"
            />
          </div>
          {([
            ['subj-pure-math', 'Pure Maths', distPure, setDistPure],
            ['subj-applied-math', 'Applied Maths', distApplied, setDistApplied],
            ['subj-physics', 'Physics', distPhysics, setDistPhysics],
            ['subj-ict', 'ICT', distIct, setDistIct],
          ] as const).map(([sid, label, val, setter]) => {
            const vis = getSubjectVisual(sid, label, isDark);
            return (
              <div key={sid}>
                <label className="block text-[11px] font-bold" style={{color: vis.text}}>
                  {label}
                </label>
                <input
                  type="number"
                  min={0}
                  max={50}
                  value={val}
                  onChange={(e) => setter(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border px-3 py-1.5 text-sm font-bold tabular-nums"
                  style={{borderColor: vis.border}}
                />
              </div>
            );
          })}
          <div className="flex flex-col justify-end gap-1.5">
            <button
              type="button"
              onClick={saveSettingsOnly}
              className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-xs font-semibold hover:bg-[#EFF6FF]"
            >
              Save Target
            </button>
            <button
              type="button"
              onClick={handleGenerateSmart}
              className="inline-flex items-center justify-center gap-1 rounded-xl bg-[#2563EB] px-3 py-1.5 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Generate
            </button>
          </div>
        </div>

        {/* Manual picker */}
        <div className="flex flex-wrap items-center gap-2 border-t border-[#EFF6FF] pt-3">
          <span className="text-xs font-semibold text-[#64748B]">Add manually:</span>
          <select
            value={pickSubject}
            onChange={(e) => {
              setPickSubject(e.target.value);
              setPickQid('');
            }}
            className="rounded-xl border border-[#DBEAFE] px-2.5 py-1.5 text-xs"
          >
            {state.subjects.slice(0, 4).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <select
            value={pickYear}
            onChange={(e) => {
              setPickYear(Number(e.target.value));
              setPickQid('');
            }}
            className="rounded-xl border border-[#DBEAFE] px-2.5 py-1.5 text-xs"
          >
            {[...PAST_PAPER_YEARS].reverse().map((yr) => (
              <option key={yr} value={yr}>
                {yr}
              </option>
            ))}
          </select>
          <select
            value={pickQid}
            onChange={(e) => setPickQid(e.target.value)}
            className="flex-1 min-w-[180px] rounded-xl border border-[#DBEAFE] px-2.5 py-1.5 text-xs"
          >
            {pickerOptions.length === 0 ? (
              <option value="">No slots initialized for this year</option>
            ) : (
              pickerOptions.map((q) => (
                <option key={q.id} value={q.id}>
                  {q.is_completed ? '✓ ' : ''}
                  {q.question_type.toUpperCase()} #{q.question_number} — {q.title || `Question ${q.question_number}`}
                </option>
              ))
            )}
          </select>
          <button
            type="button"
            onClick={handleAddSingle}
            className="inline-flex items-center gap-1 rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-3 py-1.5 text-xs font-bold hover:bg-[#EFF6FF]"
          >
            <Plus className="h-3.5 w-3.5 text-[#2563EB]" /> Add to Day
          </button>
        </div>
      </div>

      {/* Checklist Cards */}
      {dayItems.length === 0 ? (
        <div className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-10 text-center card-shadow">
          <p className="text-sm font-semibold text-[#1E293B]">No questions queued for {selectedDate}</p>
          <p className="mx-auto mt-1 max-w-md text-xs text-[#64748B]">
            Click &ldquo;Generate&rdquo; above after initializing past-paper slots in Papers Library.
          </p>
          <button
            type="button"
            onClick={onOpenPapers}
            className="mt-4 rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
          >
            Open Past Paper Practice
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          {dayItems.map(({item, q}) => {
            const vis = getSubjectVisual(q.subject_id, '', isDark);
            const revealed = revealedIds.has(q.id);
            return (
              <div
                key={item.id}
                className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 card-shadow"
                style={{borderLeftWidth: 4, borderLeftColor: item.is_completed ? '#22C55E' : vis.color}}
              >
                <div className="flex flex-wrap items-center gap-3">
                  <input
                    type="checkbox"
                    checked={item.is_completed}
                    onChange={() => handleToggleItem(item, q)}
                    className="h-4 w-4 accent-[#22C55E] cursor-pointer"
                    aria-label={`Toggle ${q.title || q.question_number}`}
                  />
                  <span
                    className="rounded-lg px-2.5 py-0.5 text-[11px] font-bold"
                    style={{
                      backgroundColor: vis.soft,
                      color: vis.text,
                      border: `1px solid ${vis.border}`,
                    }}
                  >
                    {vis.short} · {q.year} · {q.question_type.toUpperCase()} #{q.question_number}
                  </span>
                  <span
                    className={`flex-1 text-sm font-semibold ${
                      item.is_completed ? 'line-through text-[#64748B]' : 'text-[#1E293B]'
                    }`}
                  >
                    {q.title || `${q.year} Question #${q.question_number}`}
                  </span>
                  {(q.correct_answer || q.explanation) && (
                    <button
                      type="button"
                      onClick={() =>
                        setRevealedIds((prev) => {
                          const next = new Set(prev);
                          if (next.has(q.id)) next.delete(q.id);
                          else next.add(q.id);
                          return next;
                        })
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] px-2.5 py-1 text-xs font-semibold hover:bg-[#EFF6FF]"
                    >
                      {revealed ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                      {revealed ? 'Hide' : 'Answer'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleRemoveItem(item.id)}
                    className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                    aria-label="Remove from day"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>

                {q.question_text && <p className="mt-2 pl-7 text-sm text-[#64748B]">{q.question_text}</p>}

                {q.question_type === 'mcq' && (
                  <div className="mt-2.5 flex flex-wrap gap-2 pl-7">
                    {(['A', 'B', 'C', 'D'] as const).map((opt) => {
                      const txt = q[`option_${opt.toLowerCase()}` as 'option_a' | 'option_b' | 'option_c' | 'option_d'];
                      const sel = q.selected_answer === opt;
                      return (
                        <button
                          key={opt}
                          type="button"
                          onClick={() => handlePickMcq(q.id, opt)}
                          className={`rounded-xl px-3 py-1 text-xs font-bold border ${
                            sel
                              ? 'bg-[#2563EB] text-[#FFFFFF] border-[#2563EB]'
                              : 'bg-[#F5F8FF] text-[#1E293B] border-[#DBEAFE]'
                          }`}
                        >
                          {txt ? `${opt}: ${txt}` : opt}
                        </button>
                      );
                    })}
                  </div>
                )}

                {revealed && (q.correct_answer || q.explanation) && (
                  <div className="mt-2.5 ml-7 rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] p-3 text-xs">
                    <p className="font-bold">Answer: {q.correct_answer || '—'}</p>
                    {q.explanation && <p className="mt-1 text-[#64748B]">{q.explanation}</p>}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Multi-day Practice History */}
      <div className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
        <h2 className="mb-3 text-sm font-bold text-[#1E293B]">Recent Daily Practice History</h2>
        {historyDates.length === 0 ? (
          <p className="text-xs text-[#64748B]">History builds automatically as you create daily checklists.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {historyDates.map(([dt, info]) => {
              const active = dt === selectedDate;
              return (
                <button
                  key={dt}
                  type="button"
                  onClick={() => setSelectedDate(dt)}
                  className={`rounded-xl border px-3 py-2 text-left text-xs font-bold tabular-nums transition-colors ${
                    active
                      ? 'bg-[#2563EB] text-[#FFFFFF] border-[#2563EB]'
                      : 'bg-[#F5F8FF] text-[#1E293B] border-[#DBEAFE] hover:bg-[#EFF6FF]'
                  }`}
                >
                  <div>{dt}</div>
                  <div className={`text-[11px] font-semibold ${active ? 'text-[#DBEAFE]' : 'text-[#64748B]'}`}>
                    {info.done}/{info.total} done
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
