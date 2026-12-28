import {useCallback, useEffect, useMemo, useState, type FormEvent} from 'react';
import {
  Calendar,
  CalendarClock,
  CheckSquare,
  Clock,
  Code2,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  GraduationCap,
  LayoutDashboard,
  ListChecks,
  Maximize2,
  Moon,
  Play,
  Plus,
  Settings as SettingsIcon,
  Sun,
  Trash2,
  Upload,
} from 'lucide-react';
import type {User} from 'firebase/auth';
import {CalendarView} from './components/CalendarView';
import {CsvManagerView} from './components/CsvManagerView';
import {DailyQuestionsView} from './components/DailyQuestionsView';
import {DashboardView} from './components/DashboardView';
import {FullscreenTimer} from './components/FullscreenTimer';
import {PapersView} from './components/PapersView';
import {SettingsView} from './components/SettingsView';
import {SourceExplorer} from './components/SourceExplorer';
import {YouTubeFocusPlayer} from './components/YouTubeFocusPlayer';
import {getSubjectVisual} from './utils/gamification';
import type {ImportEntityType} from './csvUtils';
import {TRANSLATIONS} from './i18n';
import {
  clearAccessToken,
  connectGoogleCalendar,
  disconnectGoogleCalendar,
  getAccessToken,
  initGoogleAuth,
} from './services/googleAuth';
import {
  GoogleApiError,
  deleteGoogleEvent,
  fetchGoogleCalendarEvents,
  upsertGoogleEvent,
} from './services/googleCalendar';
import {loadStore, makeId, saveStore, todayIso} from './storage';
import {
  DAYS_OF_WEEK,
  type AppStoreState,
  type CalendarEvent,
  type CalendarSyncQueueEntry,
  type NavKey,
  type TaskPriority,
} from './types';

function daysUntil(isoDate: string): number {
  const target = new Date(`${isoDate}T00:00:00`);
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  return Math.max(0, Math.ceil((target.getTime() - now.getTime()) / 86_400_000));
}

function getMonday(offsetWeeks: number): Date {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  const diff = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - diff + offsetWeeks * 7);
  return d;
}

function formatDateIso(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export default function App() {
  const [state, setState] = useState<AppStoreState>(() => loadStore());
  const [nav, setNav] = useState<NavKey>('dashboard');
  const [csvInitialType, setCsvInitialType] = useState<ImportEntityType>('daily_tasks');

  // Timer state
  const [timerOpen, setTimerOpen] = useState(false);
  const [timerSubjectId, setTimerSubjectId] = useState<string>('');
  const [timerAutoStart, setTimerAutoStart] = useState(false);
  const [now, setNow] = useState(() => new Date());

  // Task manager state
  const [taskScope, setTaskScope] = useState<'today' | 'upcoming' | 'previous' | 'all'>('today');
  const [showCustomTask, setShowCustomTask] = useState(false);
  const [showPresetForm, setShowPresetForm] = useState(false);
  const [newTaskTitle, setNewTaskTitle] = useState('');
  const [newTaskSubject, setNewTaskSubject] = useState('subj-pure-math');
  const [newTaskDate, setNewTaskDate] = useState(todayIso());
  const [newTaskPriority, setNewTaskPriority] = useState<TaskPriority>('Medium');
  const [newTaskReminder, setNewTaskReminder] = useState('');

  // Study tracker state
  const [weekOffset, setWeekOffset] = useState(0);

  // Online classes form state
  const [showClassForm, setShowClassForm] = useState(false);
  const [clsName, setClsName] = useState('');
  const [clsSubject, setClsSubject] = useState('subj-pure-math');
  const [clsTeacher, setClsTeacher] = useState('');
  const [clsDay, setClsDay] = useState('Saturday');
  const [clsStart, setClsStart] = useState('08:00');
  const [clsEnd, setClsEnd] = useState('10:00');
  const [clsUrl, setClsUrl] = useState('');
  const [clsRecordingUrl, setClsRecordingUrl] = useState('');
  const [clsReminder, setClsReminder] = useState('15');
  const [classesTab, setClassesTab] = useState<'recordings' | 'manage'>('recordings');
  const [playerLaunch, setPlayerLaunch] = useState<{url: string; title: string; seq: number}>({
    url: '',
    title: '',
    seq: 0,
  });

  // Real Google Calendar OAuth & sync state (token lives in-memory inside googleAuth.ts ONLY)
  const [googleUser, setGoogleUser] = useState<User | null>(null);
  const [googleConnected, setGoogleConnected] = useState(false);
  const [googleConnecting, setGoogleConnecting] = useState(false);
  const [googleSyncing, setGoogleSyncing] = useState(false);
  const [googleNeedsReconnect, setGoogleNeedsReconnect] = useState(false);
  const [googleError, setGoogleError] = useState<string | null>(null);
  const [isOnline, setIsOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true));
  const [syncNotice, setSyncNotice] = useState<string | null>(null);

  useEffect(() => {
    saveStore(state);
  }, [state]);

  useEffect(() => {
    document.documentElement.classList.toggle('theme-dark', state.settings.theme === 'dark');
  }, [state.settings.theme]);

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  useEffect(() => {
    return initGoogleAuth(
      (user) => {
        setGoogleUser(user);
        setGoogleConnected(true);
        setGoogleNeedsReconnect(false);
        setGoogleError(null);
      },
      (restoredUser) => {
        setGoogleUser(restoredUser);
        setGoogleConnected(false);
        // If Firebase remembered the user across reload, prompt reconnect since access token is memory-only.
        setGoogleNeedsReconnect(Boolean(restoredUser));
      },
    );
  }, []);

  const subjectName = useCallback(
    (id: string) => state.subjects.find((s) => s.id === id)?.name ?? 'General',
    [state.subjects],
  );

  const handleGoogleError = useCallback((err: unknown, fallback: string) => {
    if (err instanceof GoogleApiError && err.status === 401) {
      clearAccessToken();
      setGoogleConnected(false);
      setGoogleNeedsReconnect(true);
      setGoogleError('Google Calendar session expired. Please reconnect your Google Account.');
      return;
    }
    const msg = err instanceof Error ? err.message : fallback;
    setGoogleError(msg);
  }, []);

  // Push pending queue + fetch upcoming Google Calendar events without duplicates.
  const runGoogleSync = useCallback(
    async (explicitToken?: string) => {
      const token = explicitToken ?? getAccessToken();
      if (!token) {
        setGoogleConnected(false);
        setGoogleNeedsReconnect(true);
        return;
      }
      if (!navigator.onLine) {
        setGoogleError('You are offline. Changes are queued safely and will sync when online.');
        return;
      }

      setGoogleSyncing(true);
      setGoogleError(null);
      setSyncNotice(null);

      try {
        // Snapshot current queue & events from state
        let nextEvents = [...state.calendar_events];
        const remainingQueue: CalendarSyncQueueEntry[] = [];

        for (const item of state.calendar_sync_queue) {
          try {
            if (item.operation === 'delete' && item.google_event_id) {
              await deleteGoogleEvent(token, item.google_event_id);
            } else if (item.operation === 'upsert') {
              const target = nextEvents.find((e) => e.id === item.local_event_id);
              if (target) {
                const {googleEventId} = await upsertGoogleEvent(
                  token,
                  target,
                  subjectName(target.subject_id),
                );
                nextEvents = nextEvents.map((e) =>
                  e.id === target.id
                    ? {...e, google_event_id: googleEventId, sync_status: 'synced' as const}
                    : e,
                );
              }
            }
          } catch (err) {
            if (err instanceof GoogleApiError && err.status === 401) throw err;
            remainingQueue.push({
              ...item,
              last_error: err instanceof Error ? err.message : 'Sync failed',
            });
          }
        }

        // Fetch real Google Calendar events across a 60-day window (past 14 days → next 46 days)
        const timeMin = new Date();
        timeMin.setDate(timeMin.getDate() - 14);
        const timeMax = new Date();
        timeMax.setDate(timeMax.getDate() + 46);
        const remoteEvents = await fetchGoogleCalendarEvents(
          token,
          timeMin.toISOString(),
          timeMax.toISOString(),
        );

        // Merge without duplicates (match by google_event_id OR local id)
        const localByGoogleId = new Map<string, CalendarEvent>();
        const localById = new Map<string, CalendarEvent>();
        for (const ev of nextEvents) {
          if (ev.google_event_id) localByGoogleId.set(ev.google_event_id, ev);
          localById.set(ev.id, ev);
        }

        for (const remote of remoteEvents) {
          const matchByG = remote.google_event_id ? localByGoogleId.get(remote.google_event_id) : undefined;
          const matchById = localById.get(remote.id);
          const match = matchByG ?? matchById;
          if (!match) {
            nextEvents.push(remote);
          } else if (match.sync_status !== 'pending') {
            nextEvents = nextEvents.map((e) =>
              e.id === match.id
                ? {
                    ...e,
                    title: remote.title,
                    date: remote.date,
                    start_time: remote.start_time,
                    end_time: remote.end_time,
                    description: remote.description || e.description,
                    meeting_url: remote.meeting_url || e.meeting_url,
                    reminder_minutes: remote.reminder_minutes ?? e.reminder_minutes,
                    google_event_id: remote.google_event_id,
                    sync_status: 'synced' as const,
                  }
                : e,
            );
          }
        }

        const syncedAt = new Date().toISOString();
        setState((prev) => ({
          ...prev,
          calendar_events: nextEvents,
          calendar_sync_queue: remainingQueue,
          settings: {...prev.settings, last_google_sync_at: syncedAt},
        }));
        setSyncNotice(
          remainingQueue.length > 0
            ? `Synced with ${remainingQueue.length} item(s) waiting to retry.`
            : 'Google Calendar synced.',
        );
      } catch (err) {
        handleGoogleError(err, 'Unable to sync with Google Calendar right now.');
      } finally {
        setGoogleSyncing(false);
      }
    },
    [handleGoogleError, state.calendar_events, state.calendar_sync_queue, subjectName],
  );

  // Auto-flush queued calendar changes when coming back online
  useEffect(() => {
    if (isOnline && googleConnected && state.calendar_sync_queue.length > 0 && !googleSyncing) {
      void runGoogleSync();
    }
  }, [isOnline, googleConnected, state.calendar_sync_queue.length, googleSyncing, runGoogleSync]);

  const handleConnectGoogle = async () => {
    setGoogleConnecting(true);
    setGoogleError(null);
    try {
      const session = await connectGoogleCalendar();
      setGoogleUser(session.user);
      setGoogleConnected(true);
      setGoogleNeedsReconnect(false);
      await runGoogleSync(session.accessToken);
    } catch (err) {
      handleGoogleError(err, 'Google sign-in was cancelled or blocked. Allow pop-ups and try again.');
    } finally {
      setGoogleConnecting(false);
    }
  };

  const handleDisconnectGoogle = async () => {
    await disconnectGoogleCalendar();
    setGoogleUser(null);
    setGoogleConnected(false);
    setGoogleNeedsReconnect(false);
    setGoogleError(null);
    setSyncNotice('Google Calendar disconnected.');
  };

  const handleSaveCalendarEvent = async (event: CalendarEvent, syncToGoogle: boolean) => {
    const nowIso = new Date().toISOString();
    const shouldQueueOrSync = syncToGoogle || Boolean(event.google_event_id);

    // Save locally immediately (offline-first!)
    setState((prev) => {
      const exists = prev.calendar_events.some((e) => e.id === event.id);
      const updatedEvent: CalendarEvent = {
        ...event,
        sync_status: shouldQueueOrSync ? 'pending' : event.sync_status,
        updated_at: nowIso,
      };
      const nextEvents = exists
        ? prev.calendar_events.map((e) => (e.id === event.id ? updatedEvent : e))
        : [updatedEvent, ...prev.calendar_events];

      const nextQueue = shouldQueueOrSync
        ? [
            ...prev.calendar_sync_queue.filter((q) => q.local_event_id !== event.id),
            {
              id: makeId('gsync'),
              local_event_id: event.id,
              google_event_id: event.google_event_id,
              operation: 'upsert' as const,
              summary: event.title,
              created_at: nowIso,
            },
          ]
        : prev.calendar_sync_queue;

      return {
        ...prev,
        calendar_events: nextEvents,
        calendar_sync_queue: nextQueue,
      };
    });

    // If connected & online right now, push immediately!
    const token = getAccessToken();
    if (shouldQueueOrSync && googleConnected && token && navigator.onLine) {
      try {
        setGoogleSyncing(true);
        const {googleEventId} = await upsertGoogleEvent(token, event, subjectName(event.subject_id));
        setState((prev) => ({
          ...prev,
          calendar_events: prev.calendar_events.map((e) =>
            e.id === event.id
              ? {...e, google_event_id: googleEventId, sync_status: 'synced' as const}
              : e,
          ),
          calendar_sync_queue: prev.calendar_sync_queue.filter((q) => q.local_event_id !== event.id),
          settings: {...prev.settings, last_google_sync_at: new Date().toISOString()},
        }));
      } catch (err) {
        handleGoogleError(err, 'Saved locally; Google Calendar sync queued for retry.');
      } finally {
        setGoogleSyncing(false);
      }
    }
  };

  const handleDeleteCalendarEvent = async (event: CalendarEvent) => {
    const nowIso = new Date().toISOString();

    setState((prev) => ({
      ...prev,
      calendar_events: prev.calendar_events.filter((e) => e.id !== event.id),
      calendar_sync_queue: event.google_event_id
        ? [
            ...prev.calendar_sync_queue.filter((q) => q.local_event_id !== event.id),
            {
              id: makeId('gsync'),
              local_event_id: event.id,
              google_event_id: event.google_event_id,
              operation: 'delete' as const,
              summary: event.title,
              created_at: nowIso,
            },
          ]
        : prev.calendar_sync_queue.filter((q) => q.local_event_id !== event.id),
    }));

    const token = getAccessToken();
    if (event.google_event_id && googleConnected && token && navigator.onLine) {
      try {
        setGoogleSyncing(true);
        await deleteGoogleEvent(token, event.google_event_id);
        setState((prev) => ({
          ...prev,
          calendar_sync_queue: prev.calendar_sync_queue.filter((q) => q.local_event_id !== event.id),
        }));
      } catch (err) {
        handleGoogleError(err, 'Removed locally; Google Calendar deletion queued for retry.');
      } finally {
        setGoogleSyncing(false);
      }
    }
  };

  const t = TRANSLATIONS[state.settings.language];
  const today = todayIso();

  const weekSummary = useMemo(() => {
    const monday = getMonday(weekOffset);
    const days = Array.from({length: 7}, (_, i) => {
      const d = new Date(monday);
      d.setDate(monday.getDate() + i);
      return {iso: formatDateIso(d), label: d.toLocaleDateString('en-US', {weekday: 'long'})};
    });
    const startIso = days[0].iso;
    const endIso = days[6].iso;
    const bySubject: Record<string, number> = {};
    const byDay: Record<string, number> = {};
    days.forEach((d) => {
      byDay[d.iso] = 0;
    });
    let total = 0;
    for (const s of state.study_sessions) {
      if (s.session_date >= startIso && s.session_date <= endIso) {
        const name = subjectName(s.subject_id);
        bySubject[name] = (bySubject[name] || 0) + s.duration_seconds;
        byDay[s.session_date] = (byDay[s.session_date] || 0) + s.duration_seconds;
        total += s.duration_seconds;
      }
    }
    return {startIso, endIso, days, bySubject, byDay, total};
  }, [state.study_sessions, subjectName, weekOffset]);

  const filteredTasks = useMemo(() => {
    return state.tasks
      .filter((item) => {
        if (taskScope === 'today') return item.task_date === today;
        if (taskScope === 'upcoming') return item.task_date > today;
        if (taskScope === 'previous') return item.task_date < today;
        return true;
      })
      .sort((a, b) => a.task_date.localeCompare(b.task_date));
  }, [state.tasks, taskScope, today]);

  const openQuickStudy = (subjectId: string, autoStart: boolean) => {
    setTimerSubjectId(subjectId);
    setTimerAutoStart(autoStart);
    setTimerOpen(true);
  };

  const handleSaveTimerSession = (subjectId: string, durationSeconds: number) => {
    const nowIso = new Date().toISOString();
    const session = {
      id: makeId('sess'),
      subject_id: subjectId,
      session_date: todayIso(),
      started_at: nowIso,
      ended_at: nowIso,
      duration_seconds: durationSeconds,
      notes: 'Focus timer session',
    };
    setState((prev) => ({
      ...prev,
      study_sessions: [session, ...prev.study_sessions],
      sync_queue: [
        ...prev.sync_queue,
        {id: makeId('sync'), entity_type: 'study_sessions', entity_id: session.id, operation: 'upsert', created_at: nowIso},
      ],
    }));
    setTimerOpen(false);
  };

  const handleAddPresetTask = (templateId: string) => {
    const tpl = state.task_templates.find((item) => item.id === templateId);
    if (!tpl) return;
    const nowIso = new Date().toISOString();
    const task = {
      id: makeId('task'),
      subject_id: tpl.subject_id,
      title: tpl.title,
      description: tpl.description,
      task_date: todayIso(),
      priority: tpl.priority,
      is_completed: false,
      reminder_time: tpl.reminder_time,
      created_at: nowIso,
      updated_at: nowIso,
    };
    setState((prev) => ({
      ...prev,
      tasks: [task, ...prev.tasks],
      sync_queue: [
        ...prev.sync_queue,
        {id: makeId('sync'), entity_type: 'tasks', entity_id: task.id, operation: 'upsert', created_at: nowIso},
      ],
    }));
  };

  const handleAddTask = (e: FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim()) return;
    const nowIso = new Date().toISOString();
    const task = {
      id: makeId('task'),
      subject_id: newTaskSubject,
      title: newTaskTitle.trim(),
      description: '',
      task_date: newTaskDate,
      priority: newTaskPriority,
      is_completed: false,
      reminder_time: newTaskReminder.trim(),
      created_at: nowIso,
      updated_at: nowIso,
    };
    setState((prev) => ({
      ...prev,
      tasks: [task, ...prev.tasks],
      sync_queue: [
        ...prev.sync_queue,
        {id: makeId('sync'), entity_type: 'tasks', entity_id: task.id, operation: 'upsert', created_at: nowIso},
      ],
    }));
    setNewTaskTitle('');
    setNewTaskReminder('');
    setShowCustomTask(false);
  };

  const handleCreatePreset = (e: FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim()) return;
    const tpl = {
      id: makeId('tpl'),
      subject_id: newTaskSubject,
      title: newTaskTitle.trim(),
      description: '',
      priority: newTaskPriority,
      reminder_time: newTaskReminder.trim(),
    };
    setState((prev) => ({...prev, task_templates: [...prev.task_templates, tpl]}));
    setNewTaskTitle('');
    setNewTaskReminder('');
    setShowPresetForm(false);
  };

  const handleAddQuickTask = (title: string, subjectId: string) => {
    const cleanTitle = title.trim();
    if (!cleanTitle) return;
    const nowIso = new Date().toISOString();
    const task = {
      id: makeId('task'),
      subject_id: subjectId || (state.subjects[0]?.id ?? 'subj-physics'),
      title: cleanTitle,
      description: '',
      task_date: todayIso(),
      priority: 'Medium' as const,
      is_completed: false,
      reminder_time: '',
      created_at: nowIso,
      updated_at: nowIso,
    };
    setState((prev) => ({
      ...prev,
      tasks: [task, ...prev.tasks],
      sync_queue: [
        ...prev.sync_queue,
        {id: makeId('sync'), entity_type: 'tasks', entity_id: task.id, operation: 'upsert', created_at: nowIso},
      ],
    }));
  };

  const handleToggleTask = (id: string) => {
    setState((prev) => ({
      ...prev,
      tasks: prev.tasks.map((item) => (item.id === id ? {...item, is_completed: !item.is_completed} : item)),
    }));
  };

  const handleDeleteTask = (id: string) => {
    setState((prev) => ({...prev, tasks: prev.tasks.filter((item) => item.id !== id)}));
  };

  const handleAddClass = (e: FormEvent) => {
    e.preventDefault();
    if (!clsName.trim()) return;
    const cls = {
      id: makeId('cls'),
      class_name: clsName.trim(),
      subject_id: clsSubject,
      teacher_name: clsTeacher.trim(),
      day_of_week: clsDay,
      start_time: clsStart,
      end_time: clsEnd,
      meeting_url: clsUrl.trim(),
      recording_url: clsRecordingUrl.trim(),
      reminder_minutes: Number(clsReminder) || 15,
      google_event_id: null,
    };
    setState((prev) => ({...prev, classes: [...prev.classes, cls]}));
    setClsName('');
    setClsTeacher('');
    setClsUrl('');
    setClsRecordingUrl('');
    setShowClassForm(false);
  };

  // Primary navigation sections (Classes included directly in main navigation)
  const primaryNavItems: {key: NavKey; label: string; icon: typeof LayoutDashboard}[] = [
    {key: 'dashboard', label: t.nav_dashboard, icon: LayoutDashboard},
    {key: 'daily_questions', label: t.nav_daily_questions, icon: ListChecks},
    {key: 'calendar', label: t.nav_calendar, icon: Calendar},
    {key: 'tasks', label: t.nav_tasks, icon: CheckSquare},
    {key: 'tracker', label: t.nav_tracker, icon: Clock},
    {key: 'classes', label: t.nav_classes, icon: CalendarClock},
    {key: 'papers', label: t.nav_papers, icon: FileText},
    {key: 'settings', label: t.nav_settings, icon: SettingsIcon},
  ];

  // Secondary utilities
  const utilityNavItems: {key: NavKey; label: string; icon: typeof LayoutDashboard}[] = [
    {key: 'csv', label: t.nav_csv, icon: FileSpreadsheet},
    {key: 'source', label: t.nav_source, icon: Code2},
  ];

  const daysRemaining = daysUntil(state.settings.exam_date);
  const googleStatusText = !isOnline
    ? `Offline · ${state.calendar_sync_queue.length} queued`
    : googleConnected
      ? googleSyncing
        ? 'Syncing with Google Calendar...'
        : `Google Calendar connected${googleUser?.email ? ` (${googleUser.email})` : ''}`
      : googleNeedsReconnect
        ? 'Google Calendar reconnect needed'
        : 'Local only — connect Google Calendar in Settings';

  return (
    /* Full-Screen Frame wrapping the Application Container */
    <div className="min-h-screen bg-[#F5F8FF] p-2 text-[#1E293B] sm:p-3">
      <div className="flex min-h-[calc(100vh-1rem)] w-full flex-col overflow-hidden rounded-[24px] border border-[#DBEAFE] bg-[#FFFFFF] app-shell-shadow sm:min-h-[calc(100vh-1.5rem)] lg:flex-row">
        {/* FLOATING ROUNDED #EAF2FF LEFT SIDEBAR (matching reference screenshots) */}
        <aside className="m-3 flex shrink-0 flex-col rounded-[22px] border border-[#DBEAFE] bg-[#EAF2FF] px-3.5 py-5 lg:my-4 lg:ml-4 lg:mr-0 lg:w-[238px]">
          {/* App Brand Logo */}
          <div className="flex items-center gap-3 px-2.5 pb-6">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#2563EB] text-[#FFFFFF]">
              <GraduationCap className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="truncate text-sm font-bold tracking-tight text-[#1E293B]">{t.app_title}</div>
              <p className="truncate text-[11px] font-medium text-[#64748B]">{t.app_subtitle}</p>
            </div>
          </div>

          {/* Primary Navigation Items — Capsule Active State */}
          <nav className="flex-1 space-y-1.5">
            {primaryNavItems.map((item) => {
              const Icon = item.icon;
              const active = nav === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setNav(item.key)}
                  className={`flex w-full items-center gap-3 whitespace-nowrap rounded-full px-4 py-2.5 text-left text-sm transition-colors ${
                    active
                      ? 'bg-[#2563EB] font-semibold text-[#FFFFFF]'
                      : 'font-medium text-[#1E293B] hover:bg-[#DBEAFE] hover:text-[#2563EB]'
                  }`}
                >
                  <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-[#FFFFFF]' : 'text-[#2563EB]'}`} />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}

            <div className="pt-4">
              <p className="mb-1.5 px-4 text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                Tools &amp; Source
              </p>
              <div className="space-y-1">
                {utilityNavItems.map((item) => {
                  const Icon = item.icon;
                  const active = nav === item.key;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => setNav(item.key)}
                      className={`flex w-full items-center gap-3 whitespace-nowrap rounded-full px-4 py-2 text-left text-xs transition-colors ${
                        active
                          ? 'bg-[#2563EB] font-semibold text-[#FFFFFF]'
                          : 'font-medium text-[#64748B] hover:bg-[#DBEAFE] hover:text-[#2563EB]'
                      }`}
                    >
                      <Icon className={`h-3.5 w-3.5 shrink-0 ${active ? 'text-[#FFFFFF]' : 'text-[#2563EB]'}`} />
                      <span className="truncate">{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </nav>

          {/* Bottom Theme Toggle + Focus Timer Shortcut + Windows Download */}
          <div className="mt-5 space-y-2 border-t border-[#DBEAFE] pt-4">
            <button
              type="button"
              onClick={() =>
                setState((prev) => ({
                  ...prev,
                  settings: {
                    ...prev.settings,
                    theme: prev.settings.theme === 'dark' ? 'light' : 'dark',
                  },
                }))
              }
              className="flex w-full items-center justify-center gap-2 whitespace-nowrap rounded-full border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold text-[#1E293B] transition-colors hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              {state.settings.theme === 'dark' ? (
                <>
                  <Sun className="h-3.5 w-3.5 text-[#2563EB]" />
                  {t.theme_light}
                </>
              ) : (
                <>
                  <Moon className="h-3.5 w-3.5 text-[#2563EB]" />
                  {t.theme_dark}
                </>
              )}
            </button>
            <button
              type="button"
              onClick={() => openQuickStudy(state.subjects[0]?.id ?? '', false)}
              className="flex w-full items-center justify-center gap-2 whitespace-nowrap rounded-full bg-[#FFFFFF] px-3 py-2.5 text-sm font-semibold text-[#2563EB] border border-[#DBEAFE] transition-colors hover:bg-[#EFF6FF]"
            >
              <Maximize2 className="h-4 w-4" />
              {t.open_timer}
            </button>
            <a
              href="/api/download-zip"
              className="flex w-full items-center justify-center gap-2 whitespace-nowrap rounded-full border border-[#DBEAFE] bg-[#FFFFFF]/70 px-3 py-2 text-xs font-medium text-[#1E293B] transition-colors hover:bg-[#FFFFFF] hover:text-[#2563EB]"
            >
              <Download className="h-3.5 w-3.5 text-[#2563EB]" />
              Windows Source &amp; CI
            </a>
          </div>
        </aside>

        {/* MAIN CONTENT AREA */}
        <main className="min-w-0 flex-1 overflow-y-auto bg-[#FFFFFF] p-4 sm:p-5 lg:p-6">
          <div className="w-full space-y-5">
            {/* ==================== DASHBOARD (ANALYTICS + GAMIFICATION) ==================== */}
            {nav === 'dashboard' && (
              <DashboardView
                state={state}
                now={now}
                daysRemaining={daysRemaining}
                isOnline={isOnline}
                googleConnected={googleConnected}
                googleNeedsReconnect={googleNeedsReconnect}
                googleStatusText={googleStatusText}
                welcomeTitle={t.welcome_title}
                welcomeSubtitle={t.welcome_subtitle}
                onNavigate={setNav}
                onOpenTimer={openQuickStudy}
                onToggleTask={handleToggleTask}
                onAddPreset={handleAddPresetTask}
                onAddQuickTask={handleAddQuickTask}
                onDeleteTask={handleDeleteTask}
                onSaveWidgets={(widgetIds) =>
                  setState((prev) => ({
                    ...prev,
                    settings: {...prev.settings, home_widgets: widgetIds},
                  }))
                }
              />
            )}

            {/* ==================== DAILY QUESTIONS TRACKER ==================== */}
            {nav === 'daily_questions' && <DailyQuestionsView state={state} onApplyState={setState} />}

            {/* ==================== CALENDAR (IMAGE 2 INSPIRED) ==================== */}
            {nav === 'calendar' && (
              <CalendarView
                state={state}
                googleConnected={googleConnected}
                googleSyncing={googleSyncing}
                googleStatusText={googleStatusText}
                onSaveEvent={(ev, sync) => void handleSaveCalendarEvent(ev, sync)}
                onDeleteEvent={(ev) => void handleDeleteCalendarEvent(ev)}
                onSyncNow={() => void runGoogleSync()}
                onOpenSettings={() => setNav('settings')}
                labels={{
                  title: t.nav_calendar,
                  day: t.day_view,
                  week: t.week_view,
                  month: t.month_view,
                  today: t.today,
                  addEvent: t.add_event,
                  syncNow: t.sync_now,
                }}
              />
            )}

            {/* ==================== DAILY TASKS ==================== */}
            {nav === 'tasks' && (
              <div className="space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">{t.nav_tasks}</h1>
                    <p className="mt-1 text-sm text-[#64748B]">
                      Add reusable study tasks in one click — create custom entries only when needed.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="inline-flex rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-1">
                      {(['today', 'upcoming', 'previous', 'all'] as const).map((scope) => (
                        <button
                          key={scope}
                          type="button"
                          onClick={() => setTaskScope(scope)}
                          className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold capitalize ${
                            taskScope === scope
                              ? 'bg-[#2563EB] text-[#FFFFFF]'
                              : 'text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#1E293B]'
                          }`}
                        >
                          {scope}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setShowPresetForm((v) => !v);
                        setShowCustomTask(false);
                      }}
                      className="whitespace-nowrap rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                    >
                      New Preset
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setShowCustomTask((v) => !v);
                        setShowPresetForm(false);
                      }}
                      className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-xl bg-[#2563EB] px-3.5 py-2 text-xs font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Custom Task
                    </button>
                  </div>
                </div>

                <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
                  <p className="mb-3 text-xs font-semibold text-[#64748B]">
                    Quick Tasks — Click once to add to today's list
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {state.task_templates.map((tpl) => (
                      <div key={tpl.id} className="inline-flex items-center rounded-xl border border-[#DBEAFE] bg-[#F5F8FF]">
                        <button
                          type="button"
                          onClick={() => handleAddPresetTask(tpl.id)}
                          className="px-3 py-1.5 text-xs font-medium text-[#1E293B] hover:text-[#2563EB]"
                        >
                          + {tpl.title}
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setState((prev) => ({
                              ...prev,
                              task_templates: prev.task_templates.filter((item) => item.id !== tpl.id),
                            }))
                          }
                          aria-label={`Remove preset ${tpl.title}`}
                          className="border-l border-[#DBEAFE] px-2 py-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    ))}
                  </div>
                </section>

                {(showCustomTask || showPresetForm) && (
                  <form
                    onSubmit={showPresetForm ? handleCreatePreset : handleAddTask}
                    className="grid grid-cols-1 gap-3 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow md:grid-cols-6"
                  >
                    <input
                      required
                      placeholder={showPresetForm ? 'New reusable preset title' : 'Custom task title (English or සිංහල)'}
                      value={newTaskTitle}
                      onChange={(e) => setNewTaskTitle(e.target.value)}
                      className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none md:col-span-2"
                    />
                    <select
                      value={newTaskSubject}
                      onChange={(e) => setNewTaskSubject(e.target.value)}
                      className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                    >
                      {state.subjects.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                    {!showPresetForm && (
                      <input
                        type="date"
                        value={newTaskDate}
                        onChange={(e) => setNewTaskDate(e.target.value)}
                        className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                      />
                    )}
                    <select
                      value={newTaskPriority}
                      onChange={(e) => setNewTaskPriority(e.target.value as TaskPriority)}
                      className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                    >
                      <option value="Low">Low</option>
                      <option value="Medium">Medium</option>
                      <option value="High">High</option>
                    </select>
                    <button
                      type="submit"
                      className="inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                    >
                      {showPresetForm ? 'Save Preset' : t.add_task}
                    </button>
                  </form>
                )}

                <div className="overflow-x-auto rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] card-shadow">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] text-xs font-semibold text-[#64748B]">
                      <tr>
                        <th className="px-4 py-3">Done</th>
                        <th className="px-4 py-3">Task</th>
                        <th className="px-4 py-3">Subject</th>
                        <th className="px-4 py-3">Date</th>
                        <th className="px-4 py-3">Priority</th>
                        <th className="px-4 py-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EFF6FF]">
                      {filteredTasks.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="px-4 py-8 text-center text-sm text-[#64748B]">
                            No tasks in this view. Click any preset above to add one instantly.
                          </td>
                        </tr>
                      ) : (
                        filteredTasks.map((task) => {
                          const vis = getSubjectVisual(
                            task.subject_id,
                            subjectName(task.subject_id),
                            state.settings.theme === 'dark',
                          );
                          return (
                            <tr key={task.id} className="hover:bg-[#F5F8FF]">
                              <td className="px-4 py-3">
                                <input
                                  type="checkbox"
                                  checked={task.is_completed}
                                  onChange={() => handleToggleTask(task.id)}
                                  className="h-4 w-4 rounded border-[#DBEAFE] accent-[#2563EB]"
                                />
                              </td>
                              <td
                                className={`px-4 py-3 font-medium ${
                                  task.is_completed ? 'text-[#64748B] line-through' : 'text-[#1E293B]'
                                }`}
                              >
                                {task.title}
                              </td>
                              <td className="px-4 py-3">
                                <span
                                  className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-0.5 text-xs font-bold"
                                  style={{
                                    backgroundColor: vis.soft,
                                    color: vis.text,
                                    border: `1px solid ${vis.border}`,
                                  }}
                                >
                                  <span className="h-2 w-2 rounded-full" style={{backgroundColor: vis.color}} />
                                  {subjectName(task.subject_id)}
                                </span>
                              </td>
                              <td className="px-4 py-3 font-mono text-xs text-[#64748B] tabular-nums">{task.task_date}</td>
                              <td className="px-4 py-3 text-xs font-semibold text-[#2563EB]">{task.priority}</td>
                              <td className="px-4 py-3 text-right">
                                <button
                                  type="button"
                                  onClick={() => handleDeleteTask(task.id)}
                                  className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                                  aria-label={`Delete ${task.title}`}
                                >
                                  <Trash2 className="h-4 w-4" />
                                </button>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* ==================== STUDY TRACKER ==================== */}
            {nav === 'tracker' && (
              <div className="space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">{t.nav_tracker}</h1>
                    <p className="mt-1 text-sm text-[#64748B]">
                      {weekSummary.startIso} to {weekSummary.endIso} · Calculated automatically from focus timer sessions (paused time excluded).
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setWeekOffset((w) => w - 1)}
                      className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-xs font-semibold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                    >
                      Previous Week
                    </button>
                    <button
                      type="button"
                      onClick={() => setWeekOffset(0)}
                      className="rounded-xl bg-[#2563EB] px-3 py-1.5 text-xs font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                    >
                      This Week
                    </button>
                    <button
                      type="button"
                      onClick={() => setWeekOffset((w) => w + 1)}
                      className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-xs font-semibold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                    >
                      Next Week
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
                  {['Pure Mathematics', 'Applied Mathematics', 'Physics', 'ICT'].map((name) => {
                    const vis = getSubjectVisual('', name, state.settings.theme === 'dark');
                    return (
                      <div
                        key={name}
                        className="rounded-2xl border bg-[#FFFFFF] p-5 card-shadow"
                        style={{borderColor: vis.border, borderLeftWidth: 4, borderLeftColor: vis.color}}
                      >
                        <p className="flex items-center gap-1.5 text-xs font-bold" style={{color: vis.text}}>
                          <span className="h-2.5 w-2.5 rounded-full" style={{backgroundColor: vis.color}} />
                          {name}
                        </p>
                        <p className="mt-2 font-mono text-2xl font-bold text-[#1E293B] tabular-nums">
                          {((weekSummary.bySubject[name] || 0) / 3600).toFixed(2)} h
                        </p>
                      </div>
                    );
                  })}
                  <div className="rounded-2xl border border-[#2563EB] bg-[#2563EB] p-5 text-[#FFFFFF] card-shadow">
                    <p className="text-xs font-semibold text-[#DBEAFE]">Total Weekly Hours</p>
                    <p className="mt-2 font-mono text-2xl font-bold tabular-nums">
                      {(weekSummary.total / 3600).toFixed(2)} h
                    </p>
                  </div>
                </div>

                <div className="overflow-x-auto rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] card-shadow">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] text-xs font-semibold text-[#64748B]">
                      <tr>
                        <th className="px-4 py-3">Day</th>
                        <th className="px-4 py-3">Date</th>
                        <th className="px-4 py-3">Progress</th>
                        <th className="px-4 py-3 text-right">Hours Studied</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EFF6FF]">
                      {weekSummary.days.map((d) => {
                        const hrs = (weekSummary.byDay[d.iso] || 0) / 3600;
                        const pct = Math.min(100, Math.round((hrs / 8) * 100));
                        return (
                          <tr key={d.iso} className="hover:bg-[#F5F8FF]">
                            <td className="px-4 py-3 font-semibold text-[#1E293B]">{d.label}</td>
                            <td className="px-4 py-3 font-mono text-xs text-[#64748B] tabular-nums">{d.iso}</td>
                            <td className="w-48 px-4 py-3">
                              <div className="h-2 w-full overflow-hidden rounded-full bg-[#EFF6FF]">
                                <div className="h-full rounded-full bg-[#2563EB]" style={{width: `${pct}%`}} />
                              </div>
                            </td>
                            <td className="px-4 py-3 text-right font-mono text-sm font-semibold text-[#1E293B] tabular-nums">
                              {hrs.toFixed(2)} h
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* ==================== CLASSES: WATCH RECORDINGS vs ADD & MANAGE CLASSES ==================== */}
            {nav === 'classes' && (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">{t.nav_classes}</h1>
                    <p className="mt-1 text-sm text-[#64748B]">
                      Watch YouTube class recordings distraction-free (2x speed, skips, mobile data pack ready) or manage your class schedule.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="inline-flex rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-1">
                      <button
                        type="button"
                        onClick={() => setClassesTab('recordings')}
                        className={`rounded-lg px-3.5 py-1.5 text-xs font-bold transition-colors ${
                          classesTab === 'recordings'
                            ? 'bg-[#2563EB] text-[#FFFFFF]'
                            : 'text-[#64748B] hover:text-[#1E293B]'
                        }`}
                      >
                        Watch Class Recordings
                      </button>
                      <button
                        type="button"
                        onClick={() => setClassesTab('manage')}
                        className={`rounded-lg px-3.5 py-1.5 text-xs font-bold transition-colors ${
                          classesTab === 'manage'
                            ? 'bg-[#2563EB] text-[#FFFFFF]'
                            : 'text-[#64748B] hover:text-[#1E293B]'
                        }`}
                      >
                        Add &amp; Manage Classes
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setClassesTab('manage');
                        setShowClassForm(true);
                      }}
                      className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                    >
                      <Plus className="h-4 w-4" />
                      Add Class
                    </button>
                  </div>
                </div>

                {/* SUB-TAB 1: WATCH CLASS RECORDINGS (DISTRACTION-FREE YOUTUBE PLAYER) */}
                {classesTab === 'recordings' && (
                  <div className="space-y-4">
                    <YouTubeFocusPlayer
                      externalUrl={playerLaunch.url}
                      externalTitle={playerLaunch.title}
                      externalTrigger={playerLaunch.seq}
                    />

                    <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 sm:p-5 card-shadow space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h2 className="text-sm font-bold text-[#1E293B]">Saved Class Recordings</h2>
                        <button
                          type="button"
                          onClick={() => {
                            setClassesTab('manage');
                            setShowClassForm(true);
                          }}
                          className="text-xs font-bold text-[#2563EB] hover:underline"
                        >
                          + Add Class with Recording Link
                        </button>
                      </div>
                      {state.classes.some((c) => Boolean(c.recording_url?.trim())) ? (
                        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                          {state.classes
                            .filter((c) => Boolean(c.recording_url?.trim()))
                            .map((cls) => {
                              const vis = getSubjectVisual(
                                cls.subject_id,
                                subjectName(cls.subject_id),
                                state.settings.theme === 'dark',
                              );
                              return (
                                <button
                                  key={cls.id}
                                  type="button"
                                  onClick={() =>
                                    setPlayerLaunch((p) => ({
                                      url: cls.recording_url || '',
                                      title: cls.class_name,
                                      seq: p.seq + 1,
                                    }))
                                  }
                                  className="flex items-center justify-between gap-3 rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-3 text-left hover:border-[#2563EB]"
                                  style={{borderLeftWidth: 4, borderLeftColor: vis.color}}
                                >
                                  <div className="min-w-0">
                                    <p className="truncate text-xs font-bold text-[#1E293B]">{cls.class_name}</p>
                                    <p className="truncate text-[11px] font-semibold" style={{color: vis.text}}>
                                      {subjectName(cls.subject_id)} {cls.teacher_name ? `· ${cls.teacher_name}` : ''}
                                    </p>
                                  </div>
                                  <span className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-[#2563EB] px-2.5 py-1 text-[11px] font-bold text-[#FFFFFF]">
                                    <Play className="h-3 w-3" />
                                    Watch
                                  </span>
                                </button>
                              );
                            })}
                        </div>
                      ) : (
                        <p className="text-xs text-[#64748B]">
                          No saved recording links yet — paste any YouTube link in the player above, or switch to{' '}
                          <button
                            type="button"
                            onClick={() => {
                              setClassesTab('manage');
                              setShowClassForm(true);
                            }}
                            className="font-bold text-[#2563EB] hover:underline"
                          >
                            Add &amp; Manage Classes
                          </button>{' '}
                          to save class recording URLs.
                        </p>
                      )}
                    </section>
                  </div>
                )}

                {/* SUB-TAB 2: ADD & MANAGE CLASSES */}
                {classesTab === 'manage' && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setCsvInitialType('online_classes');
                          setNav('csv');
                        }}
                        className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-xs font-semibold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                      >
                        <Upload className="h-4 w-4 text-[#2563EB]" />
                        Import CSV
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowClassForm((v) => !v)}
                        className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-xs font-bold text-[#2563EB] hover:bg-[#EFF6FF]"
                      >
                        <Plus className="h-4 w-4" />
                        {showClassForm ? 'Hide Form' : 'New Class Form'}
                      </button>
                    </div>

                    {showClassForm && (
                      <form
                        onSubmit={handleAddClass}
                        className="grid grid-cols-1 gap-4 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow md:grid-cols-4"
                      >
                        <input
                          required
                          placeholder="Class name *"
                          value={clsName}
                          onChange={(e) => setClsName(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none md:col-span-2"
                        />
                        <select
                          value={clsSubject}
                          onChange={(e) => setClsSubject(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B]"
                        >
                          {state.subjects.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                        <input
                          placeholder="Teacher name"
                          value={clsTeacher}
                          onChange={(e) => setClsTeacher(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B]"
                        />
                        <select
                          value={clsDay}
                          onChange={(e) => setClsDay(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B]"
                        >
                          {DAYS_OF_WEEK.map((d) => (
                            <option key={d} value={d}>
                              {d}
                            </option>
                          ))}
                        </select>
                        <input
                          type="time"
                          value={clsStart}
                          onChange={(e) => setClsStart(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B]"
                        />
                        <input
                          type="time"
                          value={clsEnd}
                          onChange={(e) => setClsEnd(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B]"
                        />
                        <input
                          type="number"
                          min="0"
                          placeholder="Reminder mins"
                          value={clsReminder}
                          onChange={(e) => setClsReminder(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B]"
                        />
                        <input
                          placeholder="Meeting URL (https://...)"
                          value={clsUrl}
                          onChange={(e) => setClsUrl(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] md:col-span-2"
                        />
                        <input
                          placeholder="YouTube Recording URL (optional)"
                          value={clsRecordingUrl}
                          onChange={(e) => setClsRecordingUrl(e.target.value)}
                          className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] md:col-span-2"
                        />
                        <button
                          type="submit"
                          className="rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8] md:col-span-4"
                        >
                          Save Class
                        </button>
                      </form>
                    )}

                    <div className="overflow-x-auto rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] card-shadow">
                      <table className="w-full text-left text-sm">
                        <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] text-xs font-semibold text-[#64748B]">
                          <tr>
                            <th className="px-4 py-3">Day</th>
                            <th className="px-4 py-3">Time</th>
                            <th className="px-4 py-3">Class</th>
                            <th className="px-4 py-3">Subject</th>
                            <th className="px-4 py-3">Teacher</th>
                            <th className="px-4 py-3">Recording</th>
                            <th className="px-4 py-3 text-right">Actions</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#EFF6FF]">
                          {state.classes.map((cls) => {
                            const vis = getSubjectVisual(
                              cls.subject_id,
                              subjectName(cls.subject_id),
                              state.settings.theme === 'dark',
                            );
                            return (
                              <tr key={cls.id} className="hover:bg-[#F5F8FF]">
                                <td className="px-4 py-3 font-semibold text-[#1E293B]">{cls.day_of_week}</td>
                                <td className="px-4 py-3 font-mono text-xs text-[#64748B] tabular-nums">
                                  {cls.start_time}–{cls.end_time}
                                </td>
                                <td className="px-4 py-3 font-medium text-[#1E293B]">{cls.class_name}</td>
                                <td className="px-4 py-3">
                                  <span
                                    className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-0.5 text-xs font-bold"
                                    style={{
                                      backgroundColor: vis.soft,
                                      color: vis.text,
                                      border: `1px solid ${vis.border}`,
                                    }}
                                  >
                                    <span className="h-2 w-2 rounded-full" style={{backgroundColor: vis.color}} />
                                    {subjectName(cls.subject_id)}
                                  </span>
                                </td>
                                <td className="px-4 py-3 text-[#1E293B]">{cls.teacher_name || '—'}</td>
                                <td className="px-4 py-3">
                                  {cls.recording_url ? (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setClassesTab('recordings');
                                        setPlayerLaunch((p) => ({
                                          url: cls.recording_url || '',
                                          title: cls.class_name,
                                          seq: p.seq + 1,
                                        }));
                                      }}
                                      className="inline-flex items-center gap-1 rounded-lg bg-[#2563EB] px-2.5 py-1 text-xs font-bold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                                    >
                                      <Play className="h-3 w-3" />
                                      Watch Recording
                                    </button>
                                  ) : (
                                    <span className="text-xs text-[#64748B]">—</span>
                                  )}
                                </td>
                                <td className="px-4 py-3 text-right">
                                  <div className="inline-flex items-center gap-2">
                                    {cls.meeting_url && (
                                      <a
                                        href={cls.meeting_url}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2.5 py-1 text-xs font-semibold text-[#2563EB] hover:bg-[#EFF6FF]"
                                      >
                                        Open <ExternalLink className="h-3 w-3" />
                                      </a>
                                    )}
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setState((prev) => ({
                                          ...prev,
                                          classes: prev.classes.filter((c) => c.id !== cls.id),
                                        }))
                                      }
                                      className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                                      aria-label={`Delete ${cls.class_name}`}
                                    >
                                      <Trash2 className="h-4 w-4" />
                                    </button>
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* ==================== PAPERS ==================== */}
            {nav === 'papers' && <PapersView state={state} onApplyState={setState} />}

            {/* ==================== CSV IMPORT / EXPORT ==================== */}
            {nav === 'csv' && (
              <CsvManagerView
                key={csvInitialType}
                state={state}
                initialImportType={csvInitialType}
                onApplyState={setState}
              />
            )}

            {/* ==================== SETTINGS (GOOGLE CALENDAR + PREFS) ==================== */}
            {nav === 'settings' && (
              <SettingsView
                state={state}
                onUpdateState={setState}
                googleConnected={googleConnected}
                googleConnecting={googleConnecting}
                googleSyncing={googleSyncing}
                googleUserEmail={googleUser?.email ?? null}
                googleUserName={googleUser?.displayName ?? null}
                googleNeedsReconnect={googleNeedsReconnect}
                googleError={googleError ?? syncNotice}
                onConnectGoogle={() => void handleConnectGoogle()}
                onDisconnectGoogle={() => void handleDisconnectGoogle()}
                onSyncNow={() => void runGoogleSync()}
              />
            )}

            {/* ==================== PYTHON SOURCE & EXE ==================== */}
            {nav === 'source' && <SourceExplorer />}
          </div>
        </main>
      </div>

      <FullscreenTimer
        open={timerOpen}
        initialSubjectId={timerSubjectId}
        autoStart={timerAutoStart}
        subjects={state.subjects}
        labels={{
          selectSubject: t.select_subject,
          start: t.start,
          pause: t.pause,
          reset: t.reset,
          finishSave: t.finish_save,
          escHint: t.esc_hint,
        }}
        onSaveAndClose={handleSaveTimerSession}
        onCloseWithoutSave={() => setTimerOpen(false)}
      />
    </div>
  );
}
