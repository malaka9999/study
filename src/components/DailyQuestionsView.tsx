import {useMemo, useState, type Dispatch, type SetStateAction} from 'react';
import {ChevronLeft, ChevronRight, RotateCcw} from 'lucide-react';
import {addDaysIso, todayIso} from '../storage';
import {
  DAILY_QUESTION_BANK,
  SYLLABUS_TOTAL_QUESTIONS,
  getYearsForSubject,
  type AppStoreState,
  type QuestionType,
} from '../types';
import {computeMergedQuestionStats, getSubjectVisual} from '../utils/gamification';

interface DailyQuestionsViewProps {
  state: AppStoreState;
  onApplyState: Dispatch<SetStateAction<AppStoreState>>;
}

function tickKey(subjectId: string, year: number, questionType: QuestionType, num: number): string {
  return `${subjectId}:${year}:${questionType}:${num}`;
}

export function DailyQuestionsView({state, onApplyState}: DailyQuestionsViewProps) {
  const isDark = state.settings.theme === 'dark';
  const [selectedDate, setSelectedDate] = useState<string>(() => todayIso());
  const [selectedSubjectId, setSelectedSubjectId] = useState<string>('subj-physics');
  const [selectedQType, setSelectedQType] = useState<QuestionType>('mcq');
  const [selectedYear, setSelectedYear] = useState<number>(2024);

  const overview = useMemo(() => {
    const merged = computeMergedQuestionStats(state, selectedDate);
    const bucketStats = DAILY_QUESTION_BANK.map((spec) => {
      const yearTicks = new Map<number, Set<number>>();
      let completed = 0;
      let dateCount = 0;

      for (const yr of spec.years) {
        const doneSet = new Set<number>();
        const mergedYearSet = merged.bucketYearTicks.get(`${spec.subject_id}:${yr}:${spec.question_type}`);
        for (let n = 1; n <= spec.per_year; n += 1) {
          const k = tickKey(spec.subject_id, yr, spec.question_type, n);
          const dt = merged.mergedDates.get(k);
          if (dt || mergedYearSet?.has(n)) {
            doneSet.add(n);
            completed += 1;
            if (dt === selectedDate) dateCount += 1;
          }
        }
        yearTicks.set(yr, doneSet);
      }

      const remaining = Math.max(0, spec.target - completed);
      const pct = spec.target > 0 ? Math.round((completed / spec.target) * 100) : 0;
      const vis = getSubjectVisual(spec.subject_id, '', isDark);
      return {
        ...spec,
        bucketKey: `${spec.subject_id}:${spec.question_type}`,
        yearTicks,
        completed,
        remaining,
        pct,
        dateCount,
        vis,
      };
    });

    const subjectOrder = ['subj-physics', 'subj-ict', 'subj-pure-math', 'subj-applied-math'];
    const bySubject = subjectOrder.map((sid) => {
      const buckets = bucketStats.filter((b) => b.subject_id === sid);
      const years = getYearsForSubject(sid);
      const completed = buckets.reduce((a, b) => a + b.completed, 0);
      const target = buckets.reduce((a, b) => a + b.target, 0);
      const remaining = Math.max(0, target - completed);
      const dateCount = buckets.reduce((a, b) => a + b.dateCount, 0);
      const vis = getSubjectVisual(sid, '', isDark);
      return {
        subjectId: sid,
        vis,
        years,
        buckets,
        completed,
        target,
        remaining,
        dateCount,
        pct: target > 0 ? Math.round((completed / target) * 100) : 0,
      };
    });

    const totalCompleted = bucketStats.reduce((a, b) => a + b.completed, 0);
    const totalRemaining = Math.max(0, SYLLABUS_TOTAL_QUESTIONS - totalCompleted);
    const dateTotal = bucketStats.reduce((a, b) => a + b.dateCount, 0);
    const overallPct = Math.round((totalCompleted / SYLLABUS_TOTAL_QUESTIONS) * 100);

    // Recent dated history grouped by YYYY-MM-DD (merged & deduplicated)
    const histMap = new Map<
      string,
      {
        date: string;
        physics_mcq: number;
        physics_structured: number;
        ict_mcq: number;
        ict_structured: number;
        pure_short: number;
        applied_short: number;
        total: number;
      }
    >();
    for (const [k, dt] of merged.mergedDates.entries()) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(dt)) continue;
      const [sid, , qt] = k.split(':');
      let row = histMap.get(dt);
      if (!row) {
        row = {
          date: dt,
          physics_mcq: 0,
          physics_structured: 0,
          ict_mcq: 0,
          ict_structured: 0,
          pure_short: 0,
          applied_short: 0,
          total: 0,
        };
        histMap.set(dt, row);
      }
      row.total += 1;
      if (sid === 'subj-physics' && qt === 'mcq') row.physics_mcq += 1;
      else if (sid === 'subj-physics' && qt === 'structured') row.physics_structured += 1;
      else if (sid === 'subj-ict' && qt === 'mcq') row.ict_mcq += 1;
      else if (sid === 'subj-ict' && qt === 'structured') row.ict_structured += 1;
      else if (sid === 'subj-pure-math') row.pure_short += 1;
      else if (sid === 'subj-applied-math') row.applied_short += 1;
    }

    const history = Array.from(histMap.values())
      .sort((a, b) => b.date.localeCompare(a.date))
      .slice(0, 14);

    return {bucketStats, bySubject, totalCompleted, totalRemaining, dateTotal, overallPct, history};
  }, [state, selectedDate, isDark]);

  const activeSubject =
    overview.bySubject.find((s) => s.subjectId === selectedSubjectId) || overview.bySubject[0];
  const activeBucket =
    activeSubject.buckets.find((b) => b.question_type === selectedQType) || activeSubject.buckets[0];
  const activeYears = activeBucket.years;
  const safeYear = activeYears.includes(selectedYear) ? selectedYear : activeYears[activeYears.length - 1];
  const activeDoneSet = activeBucket.yearTicks.get(safeYear) || new Set<number>();

  const questionNumbers = useMemo(() => {
    const arr: number[] = [];
    for (let n = 1; n <= activeBucket.per_year; n += 1) arr.push(n);
    return arr;
  }, [activeBucket.per_year]);

  const handleSelectSubject = (sid: string) => {
    setSelectedSubjectId(sid);
    if (sid === 'subj-physics' || sid === 'subj-ict') {
      if (selectedQType !== 'mcq' && selectedQType !== 'structured') {
        setSelectedQType('mcq');
      }
    } else {
      setSelectedQType('short');
    }
    if (sid === 'subj-ict' && selectedYear < 2011) {
      setSelectedYear(2011);
    }
  };

  const toggleSingleTick = (num: number) => {
    const k = tickKey(activeSubject.subjectId, safeYear, activeBucket.question_type, num);
    const currentlyDone = activeDoneSet.has(num);
    const nextDone = !currentlyDone;
    const nowIso = new Date().toISOString();
    onApplyState((prev) => {
      const nextTicks = {...(prev.syllabus_ticks || {})};
      if (nextDone) nextTicks[k] = selectedDate;
      else delete nextTicks[k];

      // Also sync any matching slot in practice_questions / practice_history so Papers & Dashboard never diverge
      const touchedIds = new Set<string>();
      const nextQuestions = prev.practice_questions.map((q) => {
        if (
          q.subject_id === activeSubject.subjectId &&
          q.year === safeYear &&
          q.question_type === activeBucket.question_type &&
          q.question_number === num
        ) {
          touchedIds.add(q.id);
          return {...q, is_completed: nextDone, completed_at: nextDone ? nowIso : null};
        }
        return q;
      });
      const nextHistory = nextDone
        ? prev.practice_history
        : prev.practice_history.filter((h) => !touchedIds.has(h.question_id));
      const nextDaily = prev.daily_practice_items.map((item) =>
        touchedIds.has(item.question_id) && item.practice_date === selectedDate
          ? {...item, is_completed: nextDone, completed_at: nextDone ? nowIso : null}
          : item,
      );

      return {
        ...prev,
        syllabus_ticks: nextTicks,
        practice_questions: nextQuestions,
        practice_history: nextHistory,
        daily_practice_items: nextDaily,
      };
    });
  };

  const bulkToggleYear = (completed: boolean) => {
    const nowIso = new Date().toISOString();
    onApplyState((prev) => {
      const nextTicks = {...(prev.syllabus_ticks || {})};
      for (let n = 1; n <= activeBucket.per_year; n += 1) {
        const k = tickKey(activeSubject.subjectId, safeYear, activeBucket.question_type, n);
        if (completed) {
          if (!nextTicks[k] && !activeDoneSet.has(n)) nextTicks[k] = selectedDate;
        } else {
          delete nextTicks[k];
        }
      }

      const touchedIds = new Set<string>();
      const nextQuestions = prev.practice_questions.map((q) => {
        if (
          q.subject_id === activeSubject.subjectId &&
          q.year === safeYear &&
          q.question_type === activeBucket.question_type &&
          q.question_number >= 1 &&
          q.question_number <= activeBucket.per_year
        ) {
          touchedIds.add(q.id);
          if (completed && !q.is_completed) {
            return {...q, is_completed: true, completed_at: nowIso};
          }
          if (!completed && q.is_completed) {
            return {...q, is_completed: false, completed_at: null};
          }
        }
        return q;
      });
      const nextHistory = completed
        ? prev.practice_history
        : prev.practice_history.filter((h) => !touchedIds.has(h.question_id));

      return {
        ...prev,
        syllabus_ticks: nextTicks,
        practice_questions: nextQuestions,
        practice_history: nextHistory,
      };
    });
  };

  return (
    <div className="space-y-5">
      {/* Header + Date Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">Daily Questions Tracker</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Select Subject → Year → Question Numbers · Physics (2010–2026) · ICT (2011–2026) · Pure &amp; Applied (2010–2026)
          </p>
        </div>

        <div className="inline-flex items-center gap-1 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-1">
          <button
            type="button"
            onClick={() => setSelectedDate((d) => addDaysIso(d, -1))}
            className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            aria-label="Previous day"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => e.target.value && setSelectedDate(e.target.value)}
            className="border-0 bg-transparent px-2 py-1 text-xs font-semibold text-[#1E293B] focus:outline-none tabular-nums"
          />
          <button
            type="button"
            onClick={() => setSelectedDate(todayIso())}
            className="rounded-lg px-2.5 py-1 text-xs font-semibold text-[#2563EB] hover:bg-[#EFF6FF]"
          >
            Today
          </button>
          <button
            type="button"
            onClick={() => setSelectedDate((d) => addDaysIso(d, 1))}
            className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            aria-label="Next day"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Overall Syllabus Progress Summary */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div className="flex flex-wrap items-baseline gap-3">
            <h2 className="text-sm font-bold text-[#1E293B]">Overall Past-Paper Progress</h2>
            <span className="font-mono text-xs font-semibold text-[#64748B] tabular-nums">
              {overview.overallPct}% complete · {overview.totalRemaining.toLocaleString()} remaining ·{' '}
              {overview.dateTotal} logged on {selectedDate}
            </span>
          </div>
          <span className="font-mono text-base font-extrabold text-[#2563EB] tabular-nums">
            {overview.totalCompleted.toLocaleString()} / {SYLLABUS_TOTAL_QUESTIONS.toLocaleString()}
          </span>
        </div>
        <div className="h-3 w-full overflow-hidden rounded-full bg-[#EFF6FF]">
          <div
            className="h-full rounded-full bg-[#2563EB] transition-all duration-300"
            style={{width: `${overview.overallPct}%`}}
          />
        </div>
      </section>

      {/* STEP 1: Select Subject & Question Type */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-4">
        <h2 className="text-sm font-bold text-[#1E293B]">1. Select Subject &amp; Question Type</h2>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {overview.bySubject.map((subj) => {
            const active = subj.subjectId === activeSubject.subjectId;
            const yearRange = `${subj.years[0]}–${subj.years[subj.years.length - 1]}`;
            return (
              <button
                key={subj.subjectId}
                type="button"
                onClick={() => handleSelectSubject(subj.subjectId)}
                className="rounded-xl p-4 text-left transition-all"
                style={
                  active
                    ? {
                        backgroundColor: subj.vis.color,
                        color: '#FFFFFF',
                        border: `2px solid ${subj.vis.color}`,
                      }
                    : {
                        backgroundColor: subj.vis.soft,
                        color: subj.vis.text,
                        border: `1px solid ${subj.vis.border}`,
                      }
                }
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-bold">{subj.vis.name}</span>
                  <span className="font-mono text-[11px] font-semibold opacity-90">{yearRange}</span>
                </div>
                <div className="mt-2 font-mono text-xs font-bold tabular-nums">
                  {subj.completed} / {subj.target} ({subj.pct}%)
                </div>
              </button>
            );
          })}
        </div>

        {/* Question Type tabs for active subject */}
        <div className="flex flex-wrap items-center gap-2 border-t border-[#EFF6FF] pt-3">
          {activeSubject.buckets.map((b) => {
            const active = b.question_type === activeBucket.question_type;
            return (
              <button
                key={b.bucketKey}
                type="button"
                onClick={() => setSelectedQType(b.question_type)}
                className="rounded-xl px-4 py-2 text-xs font-bold tabular-nums transition-colors"
                style={
                  active
                    ? {
                        backgroundColor: activeSubject.vis.color,
                        color: '#FFFFFF',
                        border: `1px solid ${activeSubject.vis.color}`,
                      }
                    : {
                        backgroundColor: activeSubject.vis.soft,
                        color: activeSubject.vis.text,
                        border: `1px solid ${activeSubject.vis.border}`,
                      }
                }
              >
                {b.label} ({b.per_year}/yr · {b.completed}/{b.target})
              </button>
            );
          })}
        </div>
      </section>

      {/* STEP 2: Select Year */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-sm font-bold text-[#1E293B]">
            2. Select Year — {activeSubject.vis.short} {activeBucket.label}
          </h2>
          <span className="font-mono text-xs text-[#64748B] tabular-nums">
            {activeYears[0]}–{activeYears[activeYears.length - 1]} ({activeYears.length} papers ·{' '}
            {activeBucket.per_year} questions/year)
          </span>
        </div>

        <div className="grid grid-cols-3 gap-2 sm:grid-cols-6 lg:grid-cols-9">
          {activeYears.map((yr) => {
            const yrDone = activeBucket.yearTicks.get(yr)?.size || 0;
            const isSel = yr === safeYear;
            const isFull = yrDone >= activeBucket.per_year;
            return (
              <button
                key={yr}
                type="button"
                onClick={() => setSelectedYear(yr)}
                className={
                  isSel || isFull
                    ? 'rounded-xl px-2.5 py-2 text-center font-mono text-xs font-bold tabular-nums transition-colors'
                    : 'rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-2.5 py-2 text-center font-mono text-xs font-semibold text-[#1E293B] tabular-nums hover:border-[#2563EB] transition-colors'
                }
                style={
                  isSel
                    ? {
                        backgroundColor: activeSubject.vis.color,
                        color: '#FFFFFF',
                        border: `1px solid ${activeSubject.vis.color}`,
                      }
                    : isFull
                      ? {
                          backgroundColor: activeSubject.vis.soft,
                          color: activeSubject.vis.text,
                          border: `1px solid ${activeSubject.vis.color}`,
                        }
                      : undefined
                }
              >
                <div>{yr}</div>
                <div className={`text-[10px] ${isSel ? 'opacity-90' : 'text-[#64748B]'}`}>
                  {yrDone}/{activeBucket.per_year}
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* STEP 3: Numbered Question Tick Boxes */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#1E293B]">
              3. {activeSubject.vis.name} · {safeYear} · {activeBucket.label}
            </h2>
            <p className="mt-0.5 font-mono text-xs text-[#64748B] tabular-nums">
              {activeDoneSet.size} of {activeBucket.per_year} completed ·{' '}
              {Math.max(0, activeBucket.per_year - activeDoneSet.size)} remaining · Ticks recorded on {selectedDate}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => bulkToggleYear(true)}
              className="rounded-xl bg-[#2563EB] px-3.5 py-1.5 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
            >
              Tick All {activeBucket.per_year}
            </button>
            <button
              type="button"
              onClick={() => bulkToggleYear(false)}
              className="inline-flex items-center gap-1 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-xs font-semibold text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#1E293B]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Clear Year
            </button>
          </div>
        </div>

        <div
          className={`grid gap-2 ${
            activeBucket.per_year >= 10
              ? 'grid-cols-5 sm:grid-cols-10'
              : 'grid-cols-4 max-w-md'
          }`}
        >
          {questionNumbers.map((num) => {
            const done = activeDoneSet.has(num);
            return (
              <button
                key={num}
                type="button"
                onClick={() => toggleSingleTick(num)}
                aria-pressed={done}
                className={`flex h-10 items-center justify-center rounded-xl font-mono text-xs font-bold tabular-nums transition-colors ${
                  done
                    ? 'text-[#FFFFFF]'
                    : 'border border-[#DBEAFE] bg-[#F5F8FF] text-[#1E293B] hover:border-[#2563EB]'
                }`}
                style={
                  done
                    ? {
                        backgroundColor: activeSubject.vis.color,
                        border: `1px solid ${activeSubject.vis.color}`,
                      }
                    : undefined
                }
              >
                {num}
              </button>
            );
          })}
        </div>
      </section>

      {/* Recent Daily History Table */}
      <section className="overflow-x-auto rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-3">
        <h2 className="text-base font-bold text-[#1E293B]">Recent Daily Question History</h2>
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] font-semibold text-[#64748B]">
            <tr>
              <th className="px-3 py-2.5">Date</th>
              <th className="px-3 py-2.5 text-center">Physics MCQ</th>
              <th className="px-3 py-2.5 text-center">Physics Struct</th>
              <th className="px-3 py-2.5 text-center">ICT MCQ</th>
              <th className="px-3 py-2.5 text-center">ICT Struct</th>
              <th className="px-3 py-2.5 text-center">Pure Short</th>
              <th className="px-3 py-2.5 text-center">Applied Short</th>
              <th className="px-3 py-2.5 text-right">Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EFF6FF] tabular-nums">
            {overview.history.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-3 py-6 text-center text-sm text-[#64748B]">
                  No dated question logs yet — choose a Subject and Year above, then tick the questions you solved.
                </td>
              </tr>
            ) : (
              overview.history.map((row) => (
                <tr key={row.date} className="hover:bg-[#F5F8FF]">
                  <td className="px-3 py-2.5 font-mono font-semibold text-[#1E293B]">{row.date}</td>
                  <td className="px-3 py-2.5 text-center font-mono text-[#64748B]">{row.physics_mcq}</td>
                  <td className="px-3 py-2.5 text-center font-mono text-[#64748B]">{row.physics_structured}</td>
                  <td className="px-3 py-2.5 text-center font-mono text-[#64748B]">{row.ict_mcq}</td>
                  <td className="px-3 py-2.5 text-center font-mono text-[#64748B]">{row.ict_structured}</td>
                  <td className="px-3 py-2.5 text-center font-mono text-[#64748B]">{row.pure_short}</td>
                  <td className="px-3 py-2.5 text-center font-mono text-[#64748B]">{row.applied_short}</td>
                  <td className="px-3 py-2.5 text-right font-mono font-bold text-[#2563EB]">{row.total}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
