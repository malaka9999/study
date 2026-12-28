import {useMemo, useState, type ReactNode} from 'react';
import {
  ArrowDown,
  ArrowUp,
  Award,
  BookOpen,
  Calendar,
  CheckCircle2,
  Clock,
  ExternalLink,
  Flame,
  Hourglass,
  LayoutGrid,
  Play,
  RotateCcw,
  Target,
  Timer,
  Trophy,
  X,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {DEFAULT_HOME_WIDGETS, HOME_WIDGET_CATALOG, type AppStoreState, type NavKey} from '../types';
import {computeAnalytics, getSubjectVisual} from '../utils/gamification';

interface DashboardViewProps {
  state: AppStoreState;
  now: Date;
  daysRemaining: number;
  isOnline: boolean;
  googleConnected: boolean;
  googleNeedsReconnect: boolean;
  googleStatusText: string;
  welcomeTitle: string;
  welcomeSubtitle: string;
  onNavigate: (nav: NavKey) => void;
  onOpenTimer: (subjectId: string, autoStart: boolean) => void;
  onToggleTask: (id: string) => void;
  onAddPreset: (templateId: string) => void;
  onAddQuickTask?: (title: string, subjectId: string) => void;
  onDeleteTask?: (id: string) => void;
  onSaveWidgets: (widgetIds: string[]) => void;
}

const VALID_WIDGET_IDS = new Set<string>(DEFAULT_HOME_WIDGETS);

function normalizeWidgetIds(raw?: string[]): string[] {
  if (!Array.isArray(raw)) return [...DEFAULT_HOME_WIDGETS];
  const filtered: string[] = [];
  for (const id of raw) {
    if (VALID_WIDGET_IDS.has(id) && !filtered.includes(id)) {
      filtered.push(id);
    }
  }
  return filtered;
}

function computeCountdown(examDate: string, now: Date) {
  const target = new Date(`${examDate}T08:30:00`);
  if (Number.isNaN(target.getTime())) {
    return {days: 0, hours: 0, mins: 0, secs: 0};
  }
  const diffSec = Math.max(0, Math.floor((target.getTime() - now.getTime()) / 1000));
  const days = Math.floor(diffSec / 86400);
  const hours = Math.floor((diffSec % 86400) / 3600);
  const mins = Math.floor((diffSec % 3600) / 60);
  const secs = diffSec % 60;
  return {days, hours, mins, secs};
}

export function DashboardView({
  state,
  now,
  daysRemaining,
  isOnline,
  googleConnected,
  googleNeedsReconnect,
  googleStatusText,
  welcomeTitle,
  welcomeSubtitle,
  onNavigate,
  onOpenTimer,
  onToggleTask,
  onAddPreset,
  onAddQuickTask,
  onDeleteTask,
  onSaveWidgets,
}: DashboardViewProps) {
  const isDark = state.settings.theme === 'dark';
  const [timeMode, setTimeMode] = useState<'daily' | 'weekly' | 'monthly'>('daily');
  const [widgetModalOpen, setWidgetModalOpen] = useState(false);
  const [quickTaskTitle, setQuickTaskTitle] = useState('');
  const [quickTaskSubject, setQuickTaskSubject] = useState(state.subjects[0]?.id ?? 'subj-physics');

  const activeWidgetIds = useMemo(
    () => normalizeWidgetIds(state.settings.home_widgets),
    [state.settings.home_widgets],
  );
  const [draftWidgets, setDraftWidgets] = useState<string[]>(activeWidgetIds);

  const analytics = useMemo(() => computeAnalytics(state), [state]);
  const countdown = useMemo(() => computeCountdown(state.settings.exam_date, now), [state.settings.exam_date, now]);

  const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
  const todayTasks = state.tasks.filter((t) => t.task_date === todayStr);
  const todayTasksDone = todayTasks.filter((t) => t.is_completed).length;
  const dailyPct = Math.min(100, Math.round((analytics.todayCompleted * 100) / Math.max(1, analytics.todayTarget)));
  const dailyRemaining = Math.max(0, analytics.todayTarget - analytics.todayCompleted);

  const ringRadius = 56;
  const ringCirc = 2 * Math.PI * ringRadius;
  const ringOffset = ringCirc * (1 - dailyPct / 100);

  const timeChartData =
    timeMode === 'daily'
      ? analytics.studyTimeDaily
      : timeMode === 'weekly'
        ? analytics.studyTimeWeekly
        : analytics.studyTimeMonthly;

  const gridStroke = isDark ? '#1D1D24' : '#EEF2F7';
  const tickFill = isDark ? '#A1A1AA' : '#64748B';
  const tooltipStyle = {
    backgroundColor: isDark ? '#0B0B0E' : '#FFFFFF',
    border: `1px solid ${isDark ? '#27272A' : '#E2E8F0'}`,
    borderRadius: 12,
    fontSize: 12,
    color: isDark ? '#FAFAFA' : '#172554',
  };

  const kpiCards = [
    {
      label: 'Total Questions',
      value: analytics.totalQuestions.toLocaleString(),
      desc: 'Physics 918 · ICT 864 · Pure 170 · Applied 170',
      color: '#2563EB',
      icon: BookOpen,
    },
    {
      label: 'Questions Completed',
      value: analytics.completedQuestions.toLocaleString(),
      desc: analytics.totalQuestions
        ? `${analytics.questionAnalysis.pct}% complete · ${analytics.questionAnalysis.remaining.toLocaleString()} remaining`
        : 'All-time progress',
      color: '#22C55E',
      icon: CheckCircle2,
    },
    {
      label: "Today's Progress",
      value: `${analytics.todayCompleted}/${analytics.todayTarget}`,
      desc: `${dailyRemaining} remaining today`,
      color: '#8B5CF6',
      icon: Target,
    },
    {
      label: 'Current Study Streak',
      value: `${analytics.currentStreak}d`,
      desc: `Best streak: ${analytics.bestStreak} days`,
      color: '#F59E0B',
      icon: Flame,
    },
    {
      label: 'Total Study Hours',
      value: `${analytics.totalStudyHours.toFixed(1)}h`,
      desc: 'Completed focus sessions',
      color: '#14B8A6',
      icon: Clock,
    },
    {
      label: 'Papers Completed',
      value: `${analytics.papersCompleted}/${analytics.papersTotal}`,
      desc: 'Full & teacher papers',
      color: '#2563EB',
      icon: Trophy,
    },
  ];

  const weeklyGoalPct = Math.min(100, Math.round((analytics.weeklyQuestionsCompleted * 100) / analytics.weeklyGoal));

  const openWidgetPicker = () => {
    setDraftWidgets(activeWidgetIds);
    setWidgetModalOpen(true);
  };

  const toggleDraftWidget = (id: string) => {
    setDraftWidgets((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  };

  const moveDraftWidget = (id: string, dir: -1 | 1) => {
    setDraftWidgets((prev) => {
      const idx = prev.indexOf(id);
      if (idx === -1) return prev;
      const target = idx + dir;
      if (target < 0 || target >= prev.length) return prev;
      const next = [...prev];
      [next[idx], next[target]] = [next[target], next[idx]];
      return next;
    });
  };

  const catalogById = useMemo(
    () => new Map(HOME_WIDGET_CATALOG.map((w) => [w.id as string, w])),
    [],
  );

  // Ordered list of all catalog items for the modal: enabled in custom order first, then unchecked items
  const orderedDraftCatalog = useMemo(() => {
    const enabled = draftWidgets.map((id) => catalogById.get(id)).filter(Boolean);
    const disabled = HOME_WIDGET_CATALOG.filter((w) => !draftWidgets.includes(w.id));
    return [...enabled, ...disabled] as Array<(typeof HOME_WIDGET_CATALOG)[number]>;
  }, [draftWidgets, catalogById]);

  const widgetSections: Record<string, ReactNode> = {
    exam_countdown: (
      <section
        key="exam_countdown"
        className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 sm:p-5 card-shadow"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#EFF6FF] text-[#2563EB]">
              <Hourglass className="h-5 w-5" />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-[#1E293B]">G.C.E. A/L Examination Countdown</h2>
                <span className="rounded-md bg-[#EFF6FF] px-2 py-0.5 text-[11px] font-bold text-[#2563EB]">
                  Target: {state.settings.exam_date}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-[#64748B]">
                Stay focused every hour — track every remaining day until your exam begins.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {(
              [
                {label: 'Days', value: String(countdown.days)},
                {label: 'Hours', value: String(countdown.hours).padStart(2, '0')},
                {label: 'Mins', value: String(countdown.mins).padStart(2, '0')},
                {label: 'Secs', value: String(countdown.secs).padStart(2, '0')},
              ] as const
            ).map((unit) => (
              <div
                key={unit.label}
                className="min-w-[66px] rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-3 py-2 text-center"
              >
                <div className="font-mono text-xl font-extrabold text-[#2563EB] tabular-nums leading-tight">
                  {unit.value}
                </div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-[#64748B]">{unit.label}</div>
              </div>
            ))}
            <button
              type="button"
              onClick={() => onNavigate('settings')}
              className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-bold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              Change Date
            </button>
          </div>
        </div>
      </section>
    ),

    kpi_cards: (
      <div key="kpi_cards" className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {kpiCards.slice(0, 3).map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className="stat-card rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 card-shadow"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#64748B]">{card.label}</span>
                  <span
                    className="flex h-8 w-8 items-center justify-center rounded-xl"
                    style={{backgroundColor: `${card.color}18`, color: card.color}}
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                </div>
                <p className="mt-2 font-mono text-2xl font-extrabold text-[#1E293B] tabular-nums">{card.value}</p>
                <p className="mt-0.5 text-xs text-[#64748B]">{card.desc}</p>
              </div>
            );
          })}
        </div>

        {/* Inline Question & Syllabus Analysis directly attached to the Question KPIs */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 card-shadow space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-baseline gap-2.5">
              <h2 className="text-sm font-bold text-[#1E293B]">Question &amp; Syllabus Analysis</h2>
              <span className="font-mono text-xs font-semibold text-[#64748B] tabular-nums">
                {analytics.questionAnalysis.completed.toLocaleString()} /{' '}
                {analytics.questionAnalysis.totalQuestions.toLocaleString()} done ·{' '}
                {analytics.questionAnalysis.remaining.toLocaleString()} remaining ({analytics.questionAnalysis.pct}%)
              </span>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('daily_questions')}
              className="rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] px-3 py-1 text-xs font-bold text-[#2563EB] hover:bg-[#EFF6FF]"
            >
              Daily Questions
            </button>
          </div>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {analytics.questionAnalysis.bySubject.map((subj) => {
              const vis = getSubjectVisual(subj.id, subj.name, isDark);
              return (
                <div
                  key={subj.id}
                  className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-3 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 text-xs font-bold text-[#1E293B]">
                      <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{backgroundColor: vis.color}} />
                      {vis.short}
                    </span>
                    <span className="font-mono text-xs font-extrabold tabular-nums" style={{color: vis.text}}>
                      {subj.pct}%
                    </span>
                  </div>

                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-mono text-sm font-extrabold text-[#1E293B] tabular-nums">
                      {subj.completed.toLocaleString()} / {subj.target.toLocaleString()}
                    </span>
                    <span className="font-mono text-[11px] font-medium text-[#64748B] tabular-nums">
                      {subj.remaining.toLocaleString()} left
                    </span>
                  </div>

                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#EFF6FF]">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{width: `${subj.pct}%`, backgroundColor: vis.color}}
                    />
                  </div>

                  <div className="space-y-0.5 pt-0.5">
                    {subj.buckets.map((b) => (
                      <div
                        key={b.questionType}
                        className="flex items-center justify-between font-mono text-[11px] text-[#64748B] tabular-nums"
                      >
                        <span>
                          {b.label}: {b.completed}/{b.target}
                        </span>
                        <span>{b.remaining} left</span>
                      </div>
                    ))}
                    {subj.todayCount > 0 && (
                      <div
                        className="pt-0.5 font-mono text-[11px] font-bold tabular-nums"
                        style={{color: vis.text}}
                      >
                        Today: +{subj.todayCount}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {kpiCards.slice(3).map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className="stat-card rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 card-shadow"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#64748B]">{card.label}</span>
                  <span
                    className="flex h-8 w-8 items-center justify-center rounded-xl"
                    style={{backgroundColor: `${card.color}18`, color: card.color}}
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                </div>
                <p className="mt-2 font-mono text-2xl font-extrabold text-[#1E293B] tabular-nums">{card.value}</p>
                <p className="mt-0.5 text-xs text-[#64748B]">{card.desc}</p>
              </div>
            );
          })}
        </div>
      </div>
    ),

    daily_goal_row: (
      <div key="daily_goal_row" className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* D. Daily Completion Ring */}
        <section className="flex flex-col items-center justify-between rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow lg:col-span-3">
          <div className="flex w-full items-center justify-between">
            <h2 className="text-sm font-bold text-[#1E293B]">Daily Goal Progress</h2>
            <button
              type="button"
              onClick={() => onNavigate('daily_questions')}
              className="text-xs font-bold text-[#2563EB] hover:underline"
            >
              Daily Questions
            </button>
          </div>
          <div className="relative my-3 flex h-36 w-36 items-center justify-center">
            <svg className="h-full w-full -rotate-90" viewBox="0 0 140 140">
              <circle cx="70" cy="70" r={ringRadius} fill="none" stroke={gridStroke} strokeWidth="12" />
              <circle
                cx="70"
                cy="70"
                r={ringRadius}
                fill="none"
                stroke={dailyPct >= 100 ? '#22C55E' : '#2563EB'}
                strokeWidth="12"
                strokeLinecap="round"
                strokeDasharray={ringCirc}
                strokeDashoffset={ringOffset}
                className="transition-all duration-500"
              />
            </svg>
            <div className="absolute text-center">
              <div className="font-mono text-2xl font-extrabold text-[#1E293B] tabular-nums">{dailyPct}%</div>
              <div className="text-[11px] font-semibold text-[#64748B] tabular-nums">
                {analytics.todayCompleted}/{analytics.todayTarget}
              </div>
            </div>
          </div>
          <p className="text-xs font-medium text-[#64748B] tabular-nums">
            {analytics.todayCompleted} completed · {dailyRemaining} remaining
          </p>
        </section>

        {/* A. Weekly Activity Bar Chart */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow lg:col-span-5">
          <h2 className="mb-3 text-sm font-bold text-[#1E293B]">Weekly Study Activity (Mon–Sun)</h2>
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.weeklyActivity}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
                <XAxis dataKey="label" tick={{fill: tickFill, fontSize: 11}} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{fill: tickFill, fontSize: 11}} axisLine={false} tickLine={false} width={28} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="value" name="Questions" fill="#2563EB" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* C. Subject-wise Performance Donut */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow lg:col-span-4">
          <h2 className="mb-2 text-sm font-bold text-[#1E293B]">Subject-wise Performance</h2>
          <div className="flex items-center gap-3">
            <div className="h-44 w-44 shrink-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={
                      analytics.completedQuestions > 0
                        ? analytics.subjectPerformance
                        : analytics.subjectPerformance.map((s) => ({...s, display: 1}))
                    }
                    dataKey={analytics.completedQuestions > 0 ? 'completed' : 'display'}
                    nameKey="short"
                    innerRadius={42}
                    outerRadius={68}
                    paddingAngle={2}
                    stroke="none"
                  >
                    {analytics.subjectPerformance.map((s) => (
                      <Cell key={s.id} fill={analytics.completedQuestions > 0 ? s.color : gridStroke} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="flex-1 space-y-2">
              {analytics.subjectPerformance.map((s) => (
                <div key={s.id} className="flex items-center justify-between text-xs">
                  <span className="flex items-center gap-2 font-semibold text-[#1E293B]">
                    <span className="h-2.5 w-2.5 rounded-sm" style={{backgroundColor: s.color}} />
                    {s.short}
                  </span>
                  <span className="font-mono font-bold text-[#64748B] tabular-nums">{s.completed}</span>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
    ),

    monthly_time_row: (
      <div key="monthly_time_row" className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* B. Monthly Progress Line Chart */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
          <h2 className="mb-3 text-sm font-bold text-[#1E293B]">Monthly Question Progress (30 Days)</h2>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={analytics.monthlyProgress}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
                <XAxis dataKey="label" tick={{fill: tickFill, fontSize: 10}} interval={4} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{fill: tickFill, fontSize: 11}} axisLine={false} tickLine={false} width={28} />
                <Tooltip contentStyle={tooltipStyle} />
                <Line type="monotone" dataKey="value" name="Completed" stroke="#8B5CF6" strokeWidth={2.5} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* F. Study Time Analytics (Daily / Weekly / Monthly toggle) */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-[#1E293B]">Study Time Analytics (Hours)</h2>
            <div className="inline-flex rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] p-0.5">
              {(['daily', 'weekly', 'monthly'] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setTimeMode(m)}
                  className={`rounded-md px-2.5 py-1 text-[11px] font-bold capitalize ${
                    timeMode === m ? 'bg-[#2563EB] text-[#FFFFFF]' : 'text-[#64748B]'
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={timeChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
                <XAxis dataKey="label" tick={{fill: tickFill, fontSize: 11}} axisLine={false} tickLine={false} />
                <YAxis tick={{fill: tickFill, fontSize: 11}} axisLine={false} tickLine={false} width={32} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="hours" name="Hours" fill="#14B8A6" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>
    ),

    yearly_progress: (
      <section key="yearly_progress" className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
        <h2 className="mb-3 text-sm font-bold text-[#1E293B]">Year-wise Past Paper Progress (2010–2026)</h2>
        <div className="h-48 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={analytics.yearlyProgress}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
              <XAxis dataKey="year" tick={{fill: tickFill, fontSize: 10}} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{fill: tickFill, fontSize: 11}} axisLine={false} tickLine={false} width={28} />
              <Tooltip contentStyle={tooltipStyle} />
              <Bar dataKey="completed" name="Completed" fill="#F59E0B" radius={[5, 5, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    ),

    achievements: (
      <section key="achievements" className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Award className="h-5 w-5 text-[#2563EB]" />
            <h2 className="text-sm font-bold text-[#1E293B]">Achievements &amp; Streaks</h2>
          </div>
          <span className="rounded-lg bg-[#EFF6FF] px-3 py-1 text-xs font-bold text-[#2563EB] tabular-nums">
            Streak: {analytics.currentStreak}d · Best: {analytics.bestStreak}d · Personal Best:{' '}
            {analytics.personalBestDaily}/day
          </span>
        </div>

        <div className="flex items-center gap-3">
          <span className="whitespace-nowrap text-xs font-semibold text-[#64748B] tabular-nums">
            Weekly Goal: {analytics.weeklyQuestionsCompleted}/{analytics.weeklyGoal}
          </span>
          <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-[#EFF6FF]">
            <div
              className="h-full rounded-full bg-[#22C55E] transition-all duration-500"
              style={{width: `${weeklyGoalPct}%`}}
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {analytics.badges.map((b) => (
            <div
              key={b.id}
              className="rounded-xl border p-3 transition-colors"
              style={{
                borderColor: b.unlocked ? b.color : isDark ? '#27272A' : '#E2E8F0',
                backgroundColor: b.unlocked ? `${b.color}12` : isDark ? '#121216' : '#F8FAFC',
              }}
            >
              <div className="flex items-center justify-between text-[11px] font-bold">
                <span style={{color: b.unlocked ? b.color : '#A1A1AA'}}>{b.unlocked ? '★ UNLOCKED' : 'LOCKED'}</span>
                <span className="font-mono text-[#64748B] tabular-nums">
                  {b.current}/{b.target}
                </span>
              </div>
              <p className="mt-1 text-xs font-bold text-[#1E293B]">{b.title}</p>
              <p className="mt-0.5 text-[11px] text-[#64748B]">{b.desc}</p>
            </div>
          ))}
        </div>
      </section>
    ),

    quick_actions_row: (
      <div key="quick_actions_row" className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Quick Start Study + Tasks */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow lg:col-span-5 space-y-4">
          <h2 className="text-sm font-bold text-[#1E293B]">Quick Start Study</h2>
          <div className="grid grid-cols-2 gap-2.5">
            {state.subjects.slice(0, 4).map((subj) => {
              const vis = getSubjectVisual(subj.id, subj.name, isDark);
              return (
                <button
                  key={subj.id}
                  type="button"
                  onClick={() => onOpenTimer(subj.id, true)}
                  className="flex flex-col justify-between rounded-xl p-3 text-left transition-transform hover:-translate-y-0.5"
                  style={{
                    backgroundColor: vis.soft,
                    border: `1px solid ${vis.border}`,
                    borderLeftWidth: 4,
                    borderLeftColor: vis.color,
                  }}
                >
                  <span className="truncate text-xs font-bold" style={{color: vis.text}}>
                    {vis.short}
                  </span>
                  <span
                    className="mt-2 inline-flex w-fit items-center gap-1 rounded-lg px-2 py-0.5 text-[10px] font-bold text-[#FFFFFF]"
                    style={{backgroundColor: vis.color}}
                  >
                    <Play className="h-2.5 w-2.5" /> Start
                  </span>
                </button>
              );
            })}
          </div>

          <div className="border-t border-[#EFF6FF] pt-3">
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h3 className="text-xs font-bold text-[#1E293B]">Today&apos;s Tasks</h3>
                <span className="rounded-full bg-[#EFF6FF] px-2 py-0.5 text-[10px] font-bold text-[#2563EB] tabular-nums">
                  {todayTasksDone}/{todayTasks.length} done
                </span>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('tasks')}
                className="text-xs font-semibold text-[#2563EB] hover:underline"
              >
                All Tasks
              </button>
            </div>

            {onAddQuickTask && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!quickTaskTitle.trim()) return;
                  onAddQuickTask(quickTaskTitle, quickTaskSubject);
                  setQuickTaskTitle('');
                }}
                className="mb-2.5 flex flex-wrap items-center gap-1.5"
              >
                <input
                  type="text"
                  value={quickTaskTitle}
                  onChange={(e) => setQuickTaskTitle(e.target.value)}
                  placeholder="Add a task for today..."
                  className="min-w-[140px] flex-1 rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#1E293B] outline-none focus:border-[#2563EB]"
                />
                <select
                  value={quickTaskSubject}
                  onChange={(e) => setQuickTaskSubject(e.target.value)}
                  aria-label="Subject"
                  className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2 py-1.5 text-[11px] font-medium text-[#1E293B] outline-none focus:border-[#2563EB]"
                >
                  {state.subjects.map((subj) => (
                    <option key={subj.id} value={subj.id}>
                      {getSubjectVisual(subj.id, subj.name, isDark).short}
                    </option>
                  ))}
                </select>
                <button
                  type="submit"
                  className="rounded-lg bg-[#2563EB] px-2.5 py-1.5 text-[11px] font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                >
                  + Add
                </button>
              </form>
            )}

            <div className="max-h-56 space-y-2 overflow-y-auto pr-0.5">
              {todayTasks.map((task) => {
                const vis = getSubjectVisual(task.subject_id, '', isDark);
                return (
                  <div
                    key={task.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-3 py-2 text-xs"
                    style={{borderLeftWidth: 3, borderLeftColor: vis.color}}
                  >
                    <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2.5">
                      <input
                        type="checkbox"
                        checked={task.is_completed}
                        onChange={() => onToggleTask(task.id)}
                        className="h-4 w-4 shrink-0 cursor-pointer accent-[#2563EB]"
                      />
                      <span
                        className={`truncate font-semibold ${
                          task.is_completed ? 'line-through text-[#64748B]' : 'text-[#1E293B]'
                        }`}
                      >
                        {task.title}
                      </span>
                    </label>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <span
                        className="rounded-md px-1.5 py-0.5 text-[10px] font-bold"
                        style={{backgroundColor: vis.soft, color: vis.text}}
                      >
                        {vis.short}
                      </span>
                      {onDeleteTask && (
                        <button
                          type="button"
                          onClick={() => onDeleteTask(task.id)}
                          aria-label={`Delete ${task.title}`}
                          className="rounded p-0.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#EF4444]"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
              {todayTasks.length === 0 && (
                <p className="text-xs text-[#64748B]">Add a task above or click a quick preset below.</p>
              )}
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {state.task_templates.slice(0, 3).map((tpl) => (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => onAddPreset(tpl.id)}
                  className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2.5 py-1 text-[11px] font-medium hover:bg-[#EFF6FF]"
                >
                  + {tpl.title}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Upcoming Classes */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow lg:col-span-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#1E293B]">Upcoming Classes</h2>
            <button
              type="button"
              onClick={() => onNavigate('classes')}
              className="text-xs font-semibold text-[#2563EB] hover:underline"
            >
              Timetable &amp; Recordings
            </button>
          </div>
          {state.classes.slice(0, 3).map((cls) => {
            const vis = getSubjectVisual(cls.subject_id, '', isDark);
            return (
              <div
                key={cls.id}
                className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-3"
                style={{borderLeftWidth: 4, borderLeftColor: vis.color}}
              >
                <p className="text-xs font-bold text-[#1E293B]">{cls.class_name}</p>
                <p className="mt-0.5 text-[11px] text-[#64748B]">
                  {cls.day_of_week} · {cls.start_time}–{cls.end_time}
                </p>
                {cls.meeting_url && (
                  <a
                    href={cls.meeting_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-2 inline-flex items-center gap-1 rounded-lg bg-[#2563EB] px-2.5 py-1 text-[11px] font-bold text-[#FFFFFF]"
                  >
                    Join <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            );
          })}
        </section>

        {/* Google Calendar Card */}
        <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow lg:col-span-3 flex flex-col justify-between gap-3">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Calendar className="h-4 w-4 text-[#2563EB]" />
              <h2 className="text-sm font-bold text-[#1E293B]">Google Calendar</h2>
            </div>
            <p className="text-xs font-bold text-[#2563EB]">
              {googleConnected ? 'Connected' : googleNeedsReconnect ? 'Reconnect Needed' : 'Local Mode'}
            </p>
            <p className="text-xs leading-relaxed text-[#64748B]">{googleStatusText}</p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate(googleConnected ? 'calendar' : 'settings')}
            className="w-full rounded-xl bg-[#2563EB] px-3 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
          >
            {googleConnected ? 'Open Calendar' : 'Connect in Settings'}
          </button>
        </section>
      </div>
    ),
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 px-1 pt-1">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[26px] font-bold tracking-tight text-[#1E293B] leading-tight">
              {welcomeTitle}
            </h1>
            <span className="inline-flex items-center rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] px-2.5 py-0.5 text-xs font-bold text-[#2563EB]">
              {daysRemaining} days left
            </span>
            <span className="text-xs font-semibold text-[#64748B]">
              {isOnline ? (googleConnected ? 'Google Synced' : 'Offline-Ready') : 'Offline'}
            </span>
          </div>
          <p className="mt-1 text-sm text-[#64748B]">
            {now.toLocaleDateString('en-US', {weekday: 'long', day: '2-digit', month: 'long', year: 'numeric'})} ·{' '}
            {welcomeSubtitle}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-3.5 py-2 font-mono text-sm font-bold text-[#2563EB] tabular-nums">
            {now.toLocaleTimeString('en-GB', {hour12: false})}
          </div>
          <button
            type="button"
            onClick={openWidgetPicker}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-xs font-bold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
          >
            <LayoutGrid className="h-3.5 w-3.5 text-[#2563EB]" />
            + Add / Customize Widgets
          </button>
          <button
            type="button"
            onClick={() => onNavigate('papers')}
            className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-xs font-bold text-[#1E293B] hover:bg-[#EFF6FF]"
          >
            Papers Library
          </button>
          <button
            type="button"
            onClick={() => onOpenTimer(state.subjects[0]?.id ?? '', false)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
          >
            <Timer className="h-4 w-4" />
            Focus Timer
          </button>
        </div>
      </div>

      {/* Render enabled widgets in custom order */}
      {activeWidgetIds.length > 0 ? (
        activeWidgetIds.map((id) => widgetSections[id])
      ) : (
        <div className="rounded-2xl border border-dashed border-[#DBEAFE] bg-[#FFFFFF] p-10 text-center card-shadow">
          <p className="text-sm font-bold text-[#1E293B]">All Home widgets are currently hidden.</p>
          <p className="mt-1 text-xs text-[#64748B]">
            Click &ldquo;+ Add / Customize Widgets&rdquo; to add the countdown, charts, or quick study cards back.
          </p>
          <button
            type="button"
            onClick={openWidgetPicker}
            className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            Add Home Widgets
          </button>
        </div>
      )}

      {/* Customize Home Widgets Modal */}
      {widgetModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#000000]/60 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-lg rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-6 app-shell-shadow space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-[#1E293B]">Customize Home Widgets</h2>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  Choose which Dashboard widgets appear on your Home screen and reorder them.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setWidgetModalOpen(false)}
                className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="max-h-[55vh] space-y-2 overflow-y-auto pr-1">
              {orderedDraftCatalog.map((item) => {
                const enabled = draftWidgets.includes(item.id);
                const idx = draftWidgets.indexOf(item.id);
                return (
                  <div
                    key={item.id}
                    className={`flex items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 ${
                      enabled ? 'border-[#2563EB] bg-[#EFF6FF]' : 'border-[#DBEAFE] bg-[#F5F8FF]'
                    }`}
                  >
                    <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5">
                      <input
                        type="checkbox"
                        checked={enabled}
                        onChange={() => toggleDraftWidget(item.id)}
                        className="mt-0.5 h-4 w-4 accent-[#2563EB]"
                      />
                      <div className="min-w-0">
                        <p className="text-xs font-bold text-[#1E293B]">{item.title}</p>
                        <p className="text-[11px] text-[#64748B]">{item.description}</p>
                      </div>
                    </label>
                    {enabled && (
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          disabled={idx === 0}
                          onClick={() => moveDraftWidget(item.id, -1)}
                          className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] p-1 text-[#64748B] hover:text-[#2563EB] disabled:opacity-35"
                          title="Move Up"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={idx === draftWidgets.length - 1}
                          onClick={() => moveDraftWidget(item.id, 1)}
                          className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] p-1 text-[#64748B] hover:text-[#2563EB] disabled:opacity-35"
                          title="Move Down"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="flex items-center justify-between border-t border-[#EFF6FF] pt-3">
              <button
                type="button"
                onClick={() => setDraftWidgets([...DEFAULT_HOME_WIDGETS])}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Default
              </button>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setWidgetModalOpen(false)}
                  className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-xs font-semibold text-[#1E293B] hover:bg-[#EFF6FF]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => {
                    onSaveWidgets(draftWidgets);
                    setWidgetModalOpen(false);
                  }}
                  className="rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                >
                  Save Widgets
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
