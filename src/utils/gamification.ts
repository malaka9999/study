import {
  DAILY_QUESTION_BANK,
  PAST_PAPER_YEARS,
  SYLLABUS_TOTAL_QUESTIONS,
  type AppStoreState,
  type QuestionType,
} from '../types';
import {addDaysIso, todayIso} from '../storage';

export interface SubjectVisual {
  id: string;
  name: string;
  short: string;
  color: string;
  softLight: string;
  softDark: string;
  textLight: string;
  textDark: string;
  borderLight: string;
  borderDark: string;
}

export const SUBJECT_VISUALS: Record<string, SubjectVisual> = {
  'subj-pure-math': {
    id: 'subj-pure-math',
    name: 'Pure Mathematics',
    short: 'Pure Maths',
    color: '#2563EB',
    softLight: '#EFF6FF',
    softDark: '#0C1933',
    textLight: '#1D4ED8',
    textDark: '#60A5FA',
    borderLight: '#BFDBFE',
    borderDark: '#1E40AF',
  },
  'subj-applied-math': {
    id: 'subj-applied-math',
    name: 'Applied Mathematics',
    short: 'Applied Maths',
    color: '#8B5CF6',
    softLight: '#F5F3FF',
    softDark: '#1D1230',
    textLight: '#7C3AED',
    textDark: '#A78BFA',
    borderLight: '#DDD6FE',
    borderDark: '#5B21B6',
  },
  'subj-physics': {
    id: 'subj-physics',
    name: 'Physics',
    short: 'Physics',
    color: '#14B8A6',
    softLight: '#F0FDFA',
    softDark: '#092222',
    textLight: '#0F766E',
    textDark: '#2DD4BF',
    borderLight: '#99F6E4',
    borderDark: '#115E59',
  },
  'subj-ict': {
    id: 'subj-ict',
    name: 'ICT',
    short: 'ICT',
    color: '#F59E0B',
    softLight: '#FFFBEB',
    softDark: '#261A07',
    textLight: '#B45309',
    textDark: '#FBBF24',
    borderLight: '#FDE68A',
    borderDark: '#92400E',
  },
};

export function getSubjectVisual(subjectId: string, name = '', dark = false) {
  let base = SUBJECT_VISUALS[subjectId];
  if (!base) {
    const low = name.toLowerCase();
    if (low.includes('pure')) base = SUBJECT_VISUALS['subj-pure-math'];
    else if (low.includes('applied')) base = SUBJECT_VISUALS['subj-applied-math'];
    else if (low.includes('phys')) base = SUBJECT_VISUALS['subj-physics'];
    else if (low.includes('ict') || low.includes('comput')) base = SUBJECT_VISUALS['subj-ict'];
    else {
      return {
        id: subjectId,
        name: name || 'General',
        short: name || 'General',
        color: '#2563EB',
        soft: dark ? '#16161D' : '#EFF6FF',
        text: dark ? '#60A5FA' : '#1D4ED8',
        border: dark ? '#27272A' : '#DBEAFE',
      };
    }
  }
  return {
    id: base.id,
    name: base.name,
    short: base.short,
    color: base.color,
    soft: dark ? base.softDark : base.softLight,
    text: dark ? base.textDark : base.textLight,
    border: dark ? base.borderDark : base.borderLight,
  };
}

export const QUESTION_TYPES_BY_SUBJECT: Record<string, Array<{value: QuestionType; label: string}>> = {
  'subj-pure-math': [{value: 'short', label: 'Short Questions'}],
  'subj-applied-math': [{value: 'short', label: 'Short Questions'}],
  'subj-physics': [
    {value: 'mcq', label: 'MCQ'},
    {value: 'structured', label: 'Structured Questions'},
  ],
  'subj-ict': [
    {value: 'mcq', label: 'MCQ'},
    {value: 'structured', label: 'Structured Questions'},
  ],
};

export const DEFAULT_SLOT_COUNTS: Record<string, number> = {
  'subj-pure-math:short': 10,
  'subj-applied-math:short': 10,
  'subj-physics:mcq': 50,
  'subj-physics:structured': 4,
  'subj-ict:mcq': 50,
  'subj-ict:structured': 4,
};

export function getSlotCount(subjectId: string, questionType: QuestionType): number {
  const key = `${subjectId}:${questionType}`;
  if (key in DEFAULT_SLOT_COUNTS) return DEFAULT_SLOT_COUNTS[key];
  if (questionType === 'mcq') return 50;
  if (questionType === 'structured') return 4;
  return 10;
}

export const ACHIEVEMENT_DEFS = [
  {id: 'first_10', title: 'First 10 Questions', desc: 'Complete 10 past-paper questions', metric: 'totalCompleted', target: 10, color: '#2563EB'},
  {id: 'completed_50', title: '50 Questions Completed', desc: 'Reach 50 completed questions', metric: 'totalCompleted', target: 50, color: '#8B5CF6'},
  {id: 'completed_100', title: '100 Questions Completed', desc: 'Complete 100 past-paper questions', metric: 'totalCompleted', target: 100, color: '#14B8A6'},
  {id: 'completed_500', title: '500 Questions Completed', desc: 'Master 500 past-paper questions', metric: 'totalCompleted', target: 500, color: '#F59E0B'},
  {id: 'streak_7', title: '7-Day Streak', desc: 'Practice questions 7 days in a row', metric: 'bestStreak', target: 7, color: '#22C55E'},
  {id: 'streak_30', title: '30-Day Streak', desc: 'Practice questions 30 days in a row', metric: 'bestStreak', target: 30, color: '#38BDF8'},
  {id: 'daily_target', title: 'Daily Target Achieved', desc: 'Hit your daily practice target', metric: 'bestDailyRatio', target: 100, color: '#22C55E'},
  {id: 'papers_5', title: '5 Papers Completed', desc: 'Mark 5 full/teacher papers complete', metric: 'papersCompleted', target: 5, color: '#2563EB'},
] as const;

export function computeStreaks(activeDates: Set<string>, refIso = todayIso()): {current: number; best: number} {
  if (activeDates.size === 0) return {current: 0, best: 0};
  const ordered = Array.from(activeDates).sort();
  let best = 1;
  let run = 1;
  for (let i = 1; i < ordered.length; i += 1) {
    if (addDaysIso(ordered[i - 1], 1) === ordered[i]) {
      run += 1;
      if (run > best) best = run;
    } else {
      run = 1;
    }
  }
  let cursor = refIso;
  if (!activeDates.has(cursor)) {
    const yest = addDaysIso(refIso, -1);
    if (!activeDates.has(yest)) return {current: 0, best};
    cursor = yest;
  }
  let current = 0;
  while (activeDates.has(cursor)) {
    current += 1;
    cursor = addDaysIso(cursor, -1);
  }
  return {current, best: Math.max(best, current)};
}

function getMondayIso(refIso: string): string {
  const d = new Date(`${refIso}T00:00:00`);
  const diff = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - diff);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

const BUCKET_SPEC_MAP = new Map<string, {perYear: number; years: Set<number>}>(
  DAILY_QUESTION_BANK.map((b) => [
    `${b.subject_id}:${b.question_type}`,
    {perYear: b.per_year, years: new Set(b.years)},
  ]),
);

const SYLLABUS_TARGET_BY_SUBJECT = DAILY_QUESTION_BANK.reduce<Record<string, number>>((acc, b) => {
  acc[b.subject_id] = (acc[b.subject_id] || 0) + b.target;
  return acc;
}, {});

export interface QuestionBucketAnalysis {
  questionType: QuestionType;
  label: string;
  completed: number;
  target: number;
  remaining: number;
  pct: number;
}

export interface SubjectQuestionAnalysis {
  id: string;
  name: string;
  short: string;
  color: string;
  yearsLabel: string;
  completed: number;
  target: number;
  remaining: number;
  pct: number;
  todayCount: number;
  buckets: QuestionBucketAnalysis[];
}

export interface QuestionAnalysisSummary {
  totalQuestions: number;
  completed: number;
  remaining: number;
  pct: number;
  todayCompleted: number;
  bySubject: SubjectQuestionAnalysis[];
}

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function isValidCanonicalKey(sid: string, yr: number, qtype: string, num: number): boolean {
  const spec = BUCKET_SPEC_MAP.get(`${sid}:${qtype}`);
  return Boolean(spec && spec.years.has(yr) && Number.isInteger(num) && num >= 1 && num <= spec.perYear);
}

export function computeMergedQuestionStats(state: AppStoreState, referenceDate = todayIso()) {
  const pqIdToKey = new Map<string, string>();
  const mergedDates = new Map<string, string>();

  let extraTotal = 0;
  let extraCompleted = 0;
  const extraSubjTotal: Record<string, number> = {};
  const extraSubjDone: Record<string, number> = {};
  const extraYearTotal = new Map<number, number>();
  const extraYearDone = new Map<number, number>();
  const unkeyedHistoryDates: string[] = [];

  for (const q of state.practice_questions) {
    const key = `${q.subject_id}:${q.year}:${q.question_type}:${q.question_number}`;
    pqIdToKey.set(q.id, key);
    if (isValidCanonicalKey(q.subject_id, q.year, q.question_type, q.question_number)) {
      if (q.is_completed) {
        const dt = q.completed_at ? q.completed_at.slice(0, 10) : '';
        mergedDates.set(key, DATE_RE.test(dt) ? dt : 'previous');
      }
    } else {
      extraTotal += 1;
      extraSubjTotal[q.subject_id] = (extraSubjTotal[q.subject_id] || 0) + 1;
      extraYearTotal.set(q.year, (extraYearTotal.get(q.year) || 0) + 1);
      if (q.is_completed) {
        extraCompleted += 1;
        extraSubjDone[q.subject_id] = (extraSubjDone[q.subject_id] || 0) + 1;
        extraYearDone.set(q.year, (extraYearDone.get(q.year) || 0) + 1);
      }
    }
  }

  for (const h of state.practice_history) {
    if (!DATE_RE.test(h.event_date)) continue;
    const qkey = pqIdToKey.get(h.question_id);
    if (qkey) {
      if (mergedDates.has(qkey)) {
        mergedDates.set(qkey, h.event_date);
      } else if (!isValidCanonicalKey(h.subject_id, h.year, h.question_type, 1)) {
        unkeyedHistoryDates.push(h.event_date);
      }
    } else {
      unkeyedHistoryDates.push(h.event_date);
    }
  }

  for (const [key, dateVal] of Object.entries(state.syllabus_ticks || {})) {
    if (!dateVal) continue;
    const parts = key.split(':');
    if (parts.length !== 4) continue;
    const [sid, yrStr, qtype, numStr] = parts;
    const yr = Number(yrStr);
    const num = Number(numStr);
    if (!isValidCanonicalKey(sid, yr, qtype, num)) continue;
    const prev = mergedDates.get(key);
    const chosenDate = DATE_RE.test(dateVal)
      ? dateVal
      : prev && DATE_RE.test(prev)
        ? prev
        : dateVal;
    mergedDates.set(key, chosenDate);
  }

  const doneByBucket = new Map<string, number>();
  const doneBySubject: Record<string, number> = {};
  const doneByYear = new Map<number, number>();
  const dateCounts = new Map<string, number>();
  const todayBySubject: Record<string, number> = {};
  const bucketYearTicks = new Map<string, Set<number>>();

  for (const [key, dt] of mergedDates.entries()) {
    const [sid, yrStr, qtype, numStr] = key.split(':');
    const yr = Number(yrStr);
    const num = Number(numStr);
    const bucketKey = `${sid}:${qtype}`;
    const byYearKey = `${sid}:${yr}:${qtype}`;

    doneByBucket.set(bucketKey, (doneByBucket.get(bucketKey) || 0) + 1);
    doneBySubject[sid] = (doneBySubject[sid] || 0) + 1;
    doneByYear.set(yr, (doneByYear.get(yr) || 0) + 1);

    let yrSet = bucketYearTicks.get(byYearKey);
    if (!yrSet) {
      yrSet = new Set<number>();
      bucketYearTicks.set(byYearKey, yrSet);
    }
    yrSet.add(num);

    if (DATE_RE.test(dt)) {
      dateCounts.set(dt, (dateCounts.get(dt) || 0) + 1);
      if (dt === referenceDate) {
        todayBySubject[sid] = (todayBySubject[sid] || 0) + 1;
      }
    }
  }

  for (const dt of unkeyedHistoryDates) {
    dateCounts.set(dt, (dateCounts.get(dt) || 0) + 1);
  }

  const totalQuestions = SYLLABUS_TOTAL_QUESTIONS + extraTotal;
  const completedQuestions = mergedDates.size + extraCompleted;

  const subjectOrder = ['subj-physics', 'subj-ict', 'subj-pure-math', 'subj-applied-math'];
  const isDark = state.settings.theme === 'dark';
  const bySubject: SubjectQuestionAnalysis[] = subjectOrder.map((sid) => {
    const vis = getSubjectVisual(sid, '', isDark);
    const specBuckets = DAILY_QUESTION_BANK.filter((b) => b.subject_id === sid);
    const allYears = specBuckets[0]?.years ?? PAST_PAPER_YEARS;
    const yearsLabel = `${allYears[0]}–${allYears[allYears.length - 1]}`;
    const buckets: QuestionBucketAnalysis[] = specBuckets.map((b) => {
      const done = doneByBucket.get(`${sid}:${b.question_type}`) || 0;
      const rem = Math.max(0, b.target - done);
      return {
        questionType: b.question_type,
        label: b.question_type === 'structured' ? 'Structured' : b.question_type === 'mcq' ? 'MCQ' : 'Short',
        completed: done,
        target: b.target,
        remaining: rem,
        pct: b.target > 0 ? Math.round((done / b.target) * 100) : 0,
      };
    });
    const completed = buckets.reduce((a, b) => a + b.completed, 0);
    const target = buckets.reduce((a, b) => a + b.target, 0);
    const remaining = Math.max(0, target - completed);
    return {
      id: sid,
      name: vis.name,
      short: vis.short,
      color: vis.color,
      yearsLabel,
      completed,
      target,
      remaining,
      pct: target > 0 ? Math.round((completed / target) * 100) : 0,
      todayCount: todayBySubject[sid] || 0,
      buckets,
    };
  });

  const questionAnalysis: QuestionAnalysisSummary = {
    totalQuestions,
    completed: completedQuestions,
    remaining: Math.max(0, totalQuestions - completedQuestions),
    pct: totalQuestions > 0 ? Math.round((completedQuestions / totalQuestions) * 100) : 0,
    todayCompleted: dateCounts.get(referenceDate) || 0,
    bySubject,
  };

  return {
    mergedDates,
    bucketYearTicks,
    totalQuestions,
    completedQuestions,
    doneByBucket,
    doneBySubject,
    doneByYear,
    dateCounts,
    todayBySubject,
    extraSubjTotal,
    extraSubjDone,
    extraYearTotal,
    extraYearDone,
    questionAnalysis,
  };
}

export function computeAnalytics(state: AppStoreState) {
  const today = todayIso();
  const monday = getMondayIso(today);
  const dailyGoal = Math.max(1, state.settings.daily_question_target || 15);
  const weeklyGoal = Math.max(1, state.settings.weekly_question_goal || 90);

  const merged = computeMergedQuestionStats(state, today);
  const totalQuestions = merged.totalQuestions;
  const completedQuestions = merged.completedQuestions;

  const todayChecklist = state.daily_practice_items.filter((i) => i.practice_date === today);
  const todayChecklistDone = todayChecklist.filter((i) => i.is_completed).length;

  const historyByDate = merged.dateCounts;
  const todayHistoryDone = historyByDate.get(today) || 0;
  const todayCompleted = Math.max(todayChecklistDone, todayHistoryDone);
  const todayTarget = Math.max(todayChecklist.length, dailyGoal);

  const papersCompleted = state.papers.filter((p) => p.status === 'Completed').length;
  const papersTotal = state.papers.length;

  const totalStudySecs = state.study_sessions.reduce((acc, s) => acc + (s.duration_seconds || 0), 0);

  // A. Weekly Activity (Mon–Sun)
  const dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const weeklyActivity = dayNames.map((label, idx) => {
    const dt = addDaysIso(monday, idx);
    return {label, date: dt, value: historyByDate.get(dt) || 0};
  });
  const weeklyQuestionsCompleted = weeklyActivity.reduce((a, b) => a + b.value, 0);

  // B. Monthly Progress (last 30 days)
  const monthlyProgress = Array.from({length: 30}, (_, idx) => {
    const dt = addDaysIso(today, idx - 29);
    return {label: dt.slice(8), date: dt, value: historyByDate.get(dt) || 0};
  });

  // C. Subject-wise Performance
  const subjectPerformance = state.subjects.map((s) => {
    const done = (merged.doneBySubject[s.id] || 0) + (merged.extraSubjDone[s.id] || 0);
    const total = (SYLLABUS_TARGET_BY_SUBJECT[s.id] || 0) + (merged.extraSubjTotal[s.id] || 0);
    const vis = getSubjectVisual(s.id, s.name);
    return {
      id: s.id,
      name: s.name,
      short: vis.short,
      color: vis.color,
      total,
      completed: done,
    };
  });

  // E. Year-wise Past Paper Progress (2010–2026)
  const yearlyProgress = PAST_PAPER_YEARS.map((yr) => {
    const syllabusTotalForYr = yr === 2010 ? 74 : 128;
    return {
      year: yr,
      label: String(yr).slice(2),
      total: syllabusTotalForYr + (merged.extraYearTotal.get(yr) || 0),
      completed: (merged.doneByYear.get(yr) || 0) + (merged.extraYearDone.get(yr) || 0),
    };
  });

  // F. Study Time Analytics (Daily / Weekly / Monthly)
  const secsByDate = new Map<string, number>();
  for (const s of state.study_sessions) {
    secsByDate.set(s.session_date, (secsByDate.get(s.session_date) || 0) + (s.duration_seconds || 0));
  }
  const studyTimeDaily = dayNames.map((label, idx) => {
    const dt = addDaysIso(monday, idx);
    return {label, date: dt, hours: Number(((secsByDate.get(dt) || 0) / 3600).toFixed(2))};
  });

  const studyTimeWeekly = Array.from({length: 6}, (_, idx) => {
    const ws = addDaysIso(monday, (idx - 5) * 7);
    const we = addDaysIso(ws, 6);
    const secs = state.study_sessions
      .filter((s) => s.session_date >= ws && s.session_date <= we)
      .reduce((acc, s) => acc + (s.duration_seconds || 0), 0);
    return {label: ws.slice(5), hours: Number((secs / 3600).toFixed(2))};
  });

  const now = new Date(`${today}T00:00:00`);
  const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const studyTimeMonthly = Array.from({length: 6}, (_, idx) => {
    const d = new Date(now.getFullYear(), now.getMonth() - (5 - idx), 1);
    const prefix = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
    const secs = state.study_sessions
      .filter((s) => s.session_date.startsWith(prefix))
      .reduce((acc, s) => acc + (s.duration_seconds || 0), 0);
    return {label: monthNames[d.getMonth()], hours: Number((secs / 3600).toFixed(2))};
  });

  // Streaks & Badges
  const activeDates = new Set(historyByDate.keys());
  const streaks = computeStreaks(activeDates, today);
  const maxDailyHist = historyByDate.size > 0 ? Math.max(...Array.from(historyByDate.values())) : 0;
  const personalBestDaily = Math.max(state.settings.personal_best_daily || 0, maxDailyHist);
  const bestDailyRatio = Math.round((personalBestDaily * 100) / dailyGoal);

  const metricMap: Record<string, number> = {
    totalCompleted: completedQuestions,
    bestStreak: streaks.best,
    bestDailyRatio,
    papersCompleted,
  };

  const unlockedSet = new Set(state.achievements.map((a) => a.id));
  const badges = ACHIEVEMENT_DEFS.map((def) => {
    const val = metricMap[def.metric] || 0;
    const unlocked = unlockedSet.has(def.id) || val >= def.target;
    return {
      ...def,
      current: Math.min(val, def.target),
      unlocked,
    };
  });

  return {
    totalQuestions,
    completedQuestions,
    todayCompleted,
    todayTarget,
    dailyGoal,
    papersCompleted,
    papersTotal,
    totalStudyHours: Number((totalStudySecs / 3600).toFixed(1)),
    questionAnalysis: merged.questionAnalysis,
    weeklyActivity,
    monthlyProgress,
    subjectPerformance,
    yearlyProgress,
    studyTimeDaily,
    studyTimeWeekly,
    studyTimeMonthly,
    currentStreak: streaks.current,
    bestStreak: streaks.best,
    personalBestDaily,
    weeklyGoal,
    weeklyQuestionsCompleted,
    badges,
  };
}

export interface PaperYearAnalysisRow {
  key: string;
  subjectId: string;
  subjectName: string;
  year: number;
  questionType: QuestionType;
  targetCount: number;
  completedCount: number;
  remainingCount: number;
  pct: number;
  completedNumbers: number[];
  remainingNumbers: number[];
  inSelectedDate: boolean;
}

export interface PracticeAnalysis {
  totals: {
    completed: number;
    totalTracked: number;
    remaining: number;
    activePapers: number;
    pct: number;
  };
  bySubject: Array<{
    subjectId: string;
    short: string;
    completed: number;
    total: number;
    remaining: number;
    pct: number;
    yearsStarted: number;
  }>;
  byPaperYear: PaperYearAnalysisRow[];
}

export function computePracticeAnalysis(state: AppStoreState, focusDate: string): PracticeAnalysis {
  const qById = new Map(state.practice_questions.map((q) => [q.id, q]));
  const focusKeys = new Set<string>();
  for (const item of state.daily_practice_items) {
    if (item.practice_date !== focusDate) continue;
    const q = qById.get(item.question_id);
    if (q) focusKeys.add(`${q.subject_id}:${q.year}:${q.question_type}`);
  }

  // Group all existing questions by (subject, year, type)
  const groups = new Map<string, {subjectId: string; year: number; questionType: QuestionType; doneNums: Set<number>; anyNums: Set<number>}>();
  for (const q of state.practice_questions) {
    const key = `${q.subject_id}:${q.year}:${q.question_type}`;
    let g = groups.get(key);
    if (!g) {
      g = {subjectId: q.subject_id, year: q.year, questionType: q.question_type, doneNums: new Set(), anyNums: new Set()};
      groups.set(key, g);
    }
    g.anyNums.add(q.question_number);
    if (q.is_completed) g.doneNums.add(q.question_number);
  }

  const byPaperYear: PaperYearAnalysisRow[] = [];
  for (const [key, g] of groups.entries()) {
    const defaultCount = getSlotCount(g.subjectId, g.questionType);
    const maxNum = g.anyNums.size > 0 ? Math.max(...Array.from(g.anyNums)) : 0;
    const targetCount = Math.max(defaultCount, maxNum);
    const completedNumbers = Array.from(g.doneNums).sort((a, b) => a - b);
    const remainingNumbers: number[] = [];
    for (let n = 1; n <= targetCount; n += 1) {
      if (!g.doneNums.has(n)) remainingNumbers.push(n);
    }
    const completedCount = completedNumbers.length;
    const remainingCount = Math.max(0, targetCount - completedCount);
    const pct = targetCount > 0 ? Math.round((completedCount / targetCount) * 100) : 0;
    const vis = getSubjectVisual(g.subjectId);
    byPaperYear.push({
      key,
      subjectId: g.subjectId,
      subjectName: vis.short,
      year: g.year,
      questionType: g.questionType,
      targetCount,
      completedCount,
      remainingCount,
      pct,
      completedNumbers,
      remainingNumbers,
      inSelectedDate: focusKeys.has(key),
    });
  }

  // Sort: selected day's papers first, then newest year, then subject
  byPaperYear.sort((a, b) => {
    if (a.inSelectedDate !== b.inSelectedDate) return a.inSelectedDate ? -1 : 1;
    if (a.year !== b.year) return b.year - a.year;
    if (a.subjectName !== b.subjectName) return a.subjectName.localeCompare(b.subjectName);
    return a.questionType.localeCompare(b.questionType);
  });

  const bySubject = state.subjects.slice(0, 4).map((s) => {
    const vis = getSubjectVisual(s.id, s.name);
    const rows = byPaperYear.filter((r) => r.subjectId === s.id);
    const completed = rows.reduce((acc, r) => acc + r.completedCount, 0);
    const total = rows.reduce((acc, r) => acc + r.targetCount, 0);
    const remaining = Math.max(0, total - completed);
    const yearsStarted = new Set(rows.map((r) => r.year)).size;
    return {
      subjectId: s.id,
      short: vis.short,
      completed,
      total,
      remaining,
      pct: total > 0 ? Math.round((completed / total) * 100) : 0,
      yearsStarted,
    };
  });

  const totalTracked = byPaperYear.reduce((a, r) => a + r.targetCount, 0);
  const completed = byPaperYear.reduce((a, r) => a + r.completedCount, 0);
  const remaining = Math.max(0, totalTracked - completed);
  return {
    totals: {
      completed,
      totalTracked,
      remaining,
      activePapers: byPaperYear.length,
      pct: totalTracked > 0 ? Math.round((completed / totalTracked) * 100) : 0,
    },
    bySubject,
    byPaperYear,
  };
}

