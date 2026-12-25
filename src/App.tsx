import {useCallback, useEffect, useMemo, useState, type FormEvent} from 'react';
import {
  Bell,
  Calendar,
  CalendarClock,
  CheckCircle2,
  CheckSquare,
  ChevronRight,
  Clock,
  Code2,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  GraduationCap,
  LayoutDashboard,
  Maximize2,
  Moon,
  Play,
  Plus,
  Settings as SettingsIcon,
  Sun,
  Timer,
  Trash2,
  Upload,
} from 'lucide-react';
import type {User} from 'firebase/auth';
import {CalendarView} from './components/CalendarView';
import {CsvManagerView} from './components/CsvManagerView';
import {FullscreenTimer} from './components/FullscreenTimer';
import {PapersView} from './components/PapersView';
import {SettingsView} from './components/SettingsView';
import {SourceExplorer} from './components/SourceExplorer';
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
  const [clsReminder, setClsReminder] = useState('15');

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
  const todayWeekday = now.toLocaleDateString('en-US', {weekday: 'long'});

  const todayTasks = useMemo(() => state.tasks.filter((item) => item.task_date === today), [state.tasks, today]);
  const completedToday = todayTasks.filter((item) => item.is_completed).length;
  const taskProgressPct = todayTasks.length > 0 ? Math.round((completedToday / todayTasks.length) * 100) : 0;

  const todayClasses = useMemo(
    () => state.classes.filter((c) => c.day_of_week === todayWeekday),
    [state.classes, todayWeekday],
  );

  const todayCalendarEvents = useMemo(
    () =>
      state.calendar_events
        .filter((e) => e.date === today)
        .sort((a, b) => a.start_time.localeCompare(b.start_time)),
    [state.calendar_events, today],
  );

  const upcomingReminders = useMemo(() => {
    const items: Array<{id: string; time: string; title: string; subtitle: string; kind: string}> = [];
    for (const ev of state.calendar_events) {
      if (ev.date >= today && ev.reminder_minutes) {
        items.push({
          id: `rem-cal-${ev.id}`,
          time: `${ev.date === today ? 'Today' : ev.date} · ${ev.start_time}`,
          title: ev.title,
          subtitle: `${ev.reminder_minutes} min before${ev.google_event_id ? ' · Google Calendar' : ' · Local'}`,
          kind: ev.event_type,
        });
      }
    }
    for (const task of todayTasks) {
      if (!task.is_completed && task.reminder_time) {
        items.push({
          id: `rem-task-${task.id}`,
          time: `Today · ${task.reminder_time}`,
          title: task.title,
          subtitle: `${subjectName(task.subject_id)} · Task reminder`,
          kind: 'task',
        });
      }
    }
    for (const cls of todayClasses) {
      items.push({
        id: `rem-cls-${cls.id}`,
        time: `Today · ${cls.start_time}`,
        title: cls.class_name,
        subtitle: `${cls.reminder_minutes} min before · Online class`,
        kind: 'class',
      });
    }
    return items.slice(0, 5);
  }, [state.calendar_events, today, todayTasks, todayClasses, subjectName]);

  const miniCalendarDays = useMemo(() => {
    const year = now.getFullYear();
    const month = now.getMonth();
    const first = new Date(year, month, 1);
    const startOffset = (first.getDay() + 6) % 7;
    const gridStart = new Date(first);
    gridStart.setDate(first.getDate() - startOffset);
    const eventDates = new Set(state.calendar_events.map((e) => e.date));

    return Array.from({length: 35}, (_, i) => {
      const d = new Date(gridStart);
      d.setDate(gridStart.getDate() + i);
      const iso = formatDateIso(d);
      return {
        iso,
        num: d.getDate(),
        inMonth: d.getMonth() === month,
        isToday: iso === today,
        hasEvent: eventDates.has(iso),
      };
    });
  }, [now, state.calendar_events, today]);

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

  const currentWeekStats = useMemo(() => {
    const monday = getMonday(0);
    const sunday = new Date(monday);
    sunday.setDate(monday.getDate() + 6);
    const startIso = formatDateIso(monday);
    const endIso = formatDateIso(sunday);
    const bySubject: Record<string, number> = {};
    let totalSecs = 0;
    for (const s of state.study_sessions) {
      if (s.session_date >= startIso && s.session_date <= endIso) {
        const name = subjectName(s.subject_id);
        bySubject[name] = (bySubject[name] || 0) + s.duration_seconds;
        totalSecs += s.duration_seconds;
      }
    }
    return {
      totalHours: totalSecs / 3600,
      bySubject: Object.entries(bySubject).sort((a, b) => b[1] - a[1]),
    };
  }, [state.study_sessions, subjectName]);
  const currentWeekHours = currentWeekStats.totalHours;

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
      reminder_minutes: Number(clsReminder) || 15,
      google_event_id: null,
    };
    setState((prev) => ({...prev, classes: [...prev.classes, cls]}));
    setClsName('');
    setClsTeacher('');
    setClsUrl('');
    setShowClassForm(false);
  };

  // Primary 6 navigation sections requested by user
  const primaryNavItems: {key: NavKey; label: string; icon: typeof LayoutDashboard}[] = [
    {key: 'dashboard', label: t.nav_dashboard, icon: LayoutDashboard},
    {key: 'calendar', label: t.nav_calendar, icon: Calendar},
    {key: 'tasks', label: t.nav_tasks, icon: CheckSquare},
    {key: 'tracker', label: t.nav_tracker, icon: Clock},
    {key: 'papers', label: t.nav_papers, icon: FileText},
    {key: 'settings', label: t.nav_settings, icon: SettingsIcon},
  ];

  // Preserved secondary utilities
  const utilityNavItems: {key: NavKey; label: string; icon: typeof LayoutDashboard}[] = [
    {key: 'classes', label: t.nav_classes, icon: CalendarClock},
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
    /* Outer #F5F8FF Frame wrapping the Large White Rounded Application Container */
    <div className="min-h-screen bg-[#F5F8FF] p-3 text-[#1E293B] sm:p-5 lg:p-6">
      <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-[1440px] flex-col overflow-hidden rounded-[28px] border border-[#DBEAFE] bg-[#FFFFFF] app-shell-shadow lg:flex-row">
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
        <main className="min-w-0 flex-1 overflow-y-auto bg-[#FFFFFF] p-5 sm:p-6 lg:p-7">
          <div className="mx-auto max-w-[1160px] space-y-5">
            {/* ==================== DASHBOARD (3-COLUMN REFERENCE LAYOUT) ==================== */}
            {nav === 'dashboard' && (
              <div className="space-y-5">
                {/* Clean Welcome Header matching Reference Screenshot */}
                <div className="flex flex-wrap items-center justify-between gap-4 px-1 pt-1">
                  <div>
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h1 className="text-[28px] font-bold tracking-tight text-[#1E293B] leading-tight">
                        {t.welcome_title}
                      </h1>
                      <span className="inline-flex items-center rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-3 py-0.5 text-xs font-semibold text-[#2563EB]">
                        {isOnline ? (googleConnected ? 'Google Synced' : 'Active · Offline-Ready') : 'Offline Mode'}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-[#64748B]">
                      {now.toLocaleDateString('en-US', {
                        weekday: 'long',
                        day: '2-digit',
                        month: 'long',
                        year: 'numeric',
                      })}{' '}
                      · {t.welcome_subtitle}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5">
                    <div className="rounded-full border border-[#DBEAFE] bg-[#F5F8FF] px-4 py-2 font-mono text-sm font-bold text-[#2563EB] tabular-nums">
                      {now.toLocaleTimeString('en-GB', {hour12: false})}
                    </div>
                    <button
                      type="button"
                      onClick={() => openQuickStudy(state.subjects[0]?.id ?? '', false)}
                      className="inline-flex items-center gap-2 whitespace-nowrap rounded-full bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8]"
                    >
                      <Timer className="h-4 w-4" />
                      {t.open_timer}
                    </button>
                  </div>
                </div>

                {/* 3 Spacious Rounded Columns matching Reference Dashboard */}
                <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                  {/* COLUMN 1: Classes & Tasks for the Day + One-Click Presets */}
                  <div className="flex flex-col gap-5 lg:col-span-4">
                    <section className="flex h-full flex-col rounded-[22px] border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
                      <div className="mb-3.5 flex items-center justify-between gap-2">
                        <h2 className="text-base font-bold text-[#1E293B]">{t.today_classes} &amp; Tasks</h2>
                        <button
                          type="button"
                          onClick={() => setNav('classes')}
                          className="inline-flex items-center gap-1 rounded-full bg-[#EFF6FF] px-2.5 py-1 text-[11px] font-semibold text-[#2563EB] hover:bg-[#DBEAFE]"
                        >
                          Schedule
                        </button>
                      </div>

                      {/* Stacked Soft-Blue Cards (Classes) */}
                      <div className="space-y-2.5">
                        {(todayClasses.length > 0 ? todayClasses : state.classes.slice(0, 2)).map((cls) => (
                          <div
                            key={cls.id}
                            className="rounded-2xl border border-[#DBEAFE] bg-[#F5F8FF] p-3.5"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <p className="truncate text-sm font-bold text-[#1E293B]">{cls.class_name}</p>
                              <span className="shrink-0 font-mono text-[10px] font-semibold text-[#2563EB] tabular-nums">
                                {cls.start_time}
                              </span>
                            </div>
                            <p className="mt-1 text-xs text-[#64748B]">
                              {cls.day_of_week} · {cls.start_time}–{cls.end_time}
                              {cls.teacher_name ? ` · ${cls.teacher_name}` : ''}
                            </p>
                            {cls.meeting_url && (
                              <a
                                href={cls.meeting_url}
                                target="_blank"
                                rel="noreferrer"
                                className="mt-2 inline-flex items-center gap-1 rounded-full bg-[#2563EB] px-3 py-1 text-[11px] font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                              >
                                Join <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                          </div>
                        ))}
                        {state.classes.length === 0 && (
                          <div className="rounded-2xl border border-[#DBEAFE] bg-[#F5F8FF] p-3.5 text-xs text-[#64748B]">
                            No classes scheduled yet. Add weekly classes in Class Timetable.
                          </div>
                        )}
                      </div>

                      {/* Today's Tasks */}
                      <div className="mt-5 flex-1 border-t border-[#EFF6FF] pt-4">
                        <div className="mb-2.5 flex items-center justify-between">
                          <h3 className="text-sm font-bold text-[#1E293B]">{t.today_tasks}</h3>
                          <button
                            type="button"
                            onClick={() => setNav('tasks')}
                            className="inline-flex items-center gap-0.5 text-xs font-semibold text-[#2563EB] hover:underline"
                          >
                            All <ChevronRight className="h-3.5 w-3.5" />
                          </button>
                        </div>

                        {todayTasks.length === 0 ? (
                          <p className="py-2 text-xs text-[#64748B]">
                            No tasks for today yet. Tap a preset below to add one.
                          </p>
                        ) : (
                          <ul className="space-y-2">
                            {todayTasks.slice(0, 4).map((task) => (
                              <li
                                key={task.id}
                                className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2.5"
                              >
                                <label className="flex cursor-pointer items-start gap-2.5">
                                  <input
                                    type="checkbox"
                                    checked={task.is_completed}
                                    onChange={() => handleToggleTask(task.id)}
                                    className="mt-0.5 h-4 w-4 rounded border-[#DBEAFE] accent-[#2563EB]"
                                  />
                                  <span className="min-w-0">
                                    <span
                                      className={`block truncate text-xs font-semibold ${
                                        task.is_completed ? 'text-[#64748B] line-through' : 'text-[#1E293B]'
                                      }`}
                                    >
                                      {task.title}
                                    </span>
                                    <span className="mt-0.5 block truncate text-[10px] text-[#64748B]">
                                      {subjectName(task.subject_id)} · {task.priority}
                                      {task.reminder_time ? ` · ${task.reminder_time}` : ''}
                                    </span>
                                  </span>
                                </label>
                              </li>
                            ))}
                          </ul>
                        )}

                        <div className="mt-3.5 pt-3 border-t border-[#EFF6FF]">
                          <p className="mb-2 text-[11px] font-semibold text-[#64748B]">One-Click Quick Tasks</p>
                          <div className="flex flex-wrap gap-1.5">
                            {state.task_templates.slice(0, 3).map((tpl) => (
                              <button
                                key={tpl.id}
                                type="button"
                                onClick={() => handleAddPresetTask(tpl.id)}
                                className="rounded-full border border-[#DBEAFE] bg-[#F5F8FF] px-2.5 py-1 text-[11px] font-medium text-[#1E293B] transition-colors hover:border-[#2563EB] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                              >
                                + {tpl.title}
                              </button>
                            ))}
                          </div>
                        </div>
                      </div>
                    </section>
                  </div>

                  {/* COLUMN 2: Quick Start Study + KPI Badges + My Calendar Month Grid */}
                  <div className="flex flex-col gap-5 lg:col-span-4">
                    <section className="rounded-[22px] border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
                      <div className="mb-3 flex items-center justify-between">
                        <h2 className="text-base font-bold text-[#1E293B]">{t.quick_study}</h2>
                        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#EFF6FF] text-[#2563EB]">
                          <Play className="h-3.5 w-3.5" />
                        </span>
                      </div>

                      <div className="grid grid-cols-2 gap-2.5">
                        {state.subjects.slice(0, 4).map((subj) => (
                          <button
                            key={subj.id}
                            type="button"
                            onClick={() => openQuickStudy(subj.id, true)}
                            className="flex flex-col justify-between rounded-2xl border border-[#DBEAFE] bg-[#F5F8FF] p-3 text-left transition-colors hover:border-[#2563EB] hover:bg-[#EFF6FF]"
                          >
                            <span className="truncate text-xs font-bold text-[#1E293B]">{subj.name}</span>
                            <span className="mt-2 inline-flex w-fit items-center gap-1 rounded-full bg-[#2563EB] px-2.5 py-0.5 text-[10px] font-semibold text-[#FFFFFF]">
                              <Play className="h-2.5 w-2.5" /> Start
                            </span>
                          </button>
                        ))}
                      </div>

                      {/* Compact 3-Badge Study Status Row */}
                      <div className="mt-4 grid grid-cols-3 gap-2 border-t border-[#EFF6FF] pt-3.5">
                        <div className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-2.5 py-2 text-center">
                          <p className="font-mono text-base font-bold text-[#2563EB] tabular-nums">{daysRemaining}</p>
                          <p className="text-[10px] font-medium text-[#64748B]">Days Left</p>
                        </div>
                        <div className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-2.5 py-2 text-center">
                          <p className="font-mono text-base font-bold text-[#2563EB] tabular-nums">
                            {currentWeekHours.toFixed(1)}h
                          </p>
                          <p className="text-[10px] font-medium text-[#64748B]">This Week</p>
                        </div>
                        <div className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-2.5 py-2 text-center">
                          <p className="font-mono text-base font-bold text-[#2563EB] tabular-nums">
                            {completedToday}/{todayTasks.length}
                          </p>
                          <p className="text-[10px] font-medium text-[#64748B]">Tasks</p>
                        </div>
                      </div>
                      <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-[#EFF6FF]">
                        <div
                          className="h-full rounded-full bg-[#2563EB] transition-all"
                          style={{width: `${taskProgressPct}%`}}
                        />
                      </div>
                    </section>

                    {/* My Calendar Month Card */}
                    <section className="flex-1 rounded-[22px] border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
                      <div className="mb-3 flex items-center justify-between">
                        <h2 className="text-base font-bold text-[#1E293B]">My Calendar</h2>
                        <button
                          type="button"
                          onClick={() => setNav('calendar')}
                          className="inline-flex items-center gap-1 rounded-full bg-[#EFF6FF] px-2.5 py-1 text-[11px] font-semibold text-[#2563EB] hover:bg-[#DBEAFE]"
                        >
                          Open <ChevronRight className="h-3 w-3" />
                        </button>
                      </div>
                      <p className="mb-2 text-center text-xs font-bold text-[#2563EB]">
                        {now.toLocaleDateString('en-US', {month: 'long', year: 'numeric'})}
                      </p>
                      <div className="grid grid-cols-7 gap-1 text-center text-[10px] font-semibold text-[#64748B]">
                        {['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((d, i) => (
                          <div key={i} className="py-1">
                            {d}
                          </div>
                        ))}
                      </div>
                      <div className="grid grid-cols-7 gap-1 text-center">
                        {miniCalendarDays.map((day) => (
                          <button
                            key={day.iso}
                            type="button"
                            onClick={() => setNav('calendar')}
                            className={`relative flex h-8 flex-col items-center justify-center rounded-lg text-xs font-semibold tabular-nums transition-colors ${
                              day.isToday
                                ? 'bg-[#2563EB] text-[#FFFFFF]'
                                : day.hasEvent
                                  ? 'bg-[#EFF6FF] text-[#2563EB] hover:bg-[#DBEAFE]'
                                  : day.inMonth
                                    ? 'text-[#1E293B] hover:bg-[#F5F8FF]'
                                    : 'text-[#64748B]/45 hover:bg-[#F5F8FF]'
                            }`}
                          >
                            <span>{day.num}</span>
                          </button>
                        ))}
                      </div>
                    </section>
                  </div>

                  {/* COLUMN 3: Google Calendar Sync + Upcoming Reminders + Subject Summary */}
                  <div className="flex flex-col gap-5 lg:col-span-4">
                    <section className="flex h-full flex-col rounded-[22px] border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
                      <div className="mb-3.5 flex items-center justify-between gap-2">
                        <h2 className="text-base font-bold text-[#1E293B]">Reminders &amp; Sync</h2>
                        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#EFF6FF] text-[#2563EB]">
                          <Bell className="h-3.5 w-3.5" />
                        </span>
                      </div>

                      {/* Google Calendar Sync Status Box */}
                      <div className="rounded-2xl border border-[#DBEAFE] bg-[#EAF2FF] p-4">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-[#1E293B]">Google Calendar</span>
                          <span className="rounded-full bg-[#FFFFFF] px-2 py-0.5 text-[10px] font-semibold text-[#2563EB] border border-[#DBEAFE]">
                            {googleConnected ? 'Connected' : googleNeedsReconnect ? 'Reconnect' : 'Local Mode'}
                          </span>
                        </div>
                        <p className="mt-1.5 text-[11px] leading-relaxed text-[#64748B]">{googleStatusText}</p>
                        <button
                          type="button"
                          onClick={() => setNav(googleConnected ? 'calendar' : 'settings')}
                          className="mt-3 w-full rounded-full bg-[#2563EB] px-3 py-1.5 text-xs font-semibold text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8]"
                        >
                          {googleConnected
                            ? `Open Calendar (${state.calendar_sync_queue.length} queued)`
                            : 'Connect Google Calendar'}
                        </button>
                      </div>

                      {/* Upcoming Reminders List */}
                      <div className="mt-4 flex-1">
                        <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-[#64748B]">
                          {t.upcoming_reminders}
                        </h3>
                        {upcomingReminders.length === 0 ? (
                          <p className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-3 text-xs text-[#64748B]">
                            No upcoming reminders scheduled yet. Add an event in Calendar with a reminder.
                          </p>
                        ) : (
                          <div className="space-y-2">
                            {upcomingReminders.slice(0, 4).map((rem) => (
                              <div
                                key={rem.id}
                                className="rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-3 py-2.5"
                              >
                                <p className="font-mono text-[10px] font-semibold text-[#2563EB] tabular-nums">
                                  {rem.time}
                                </p>
                                <p className="mt-0.5 truncate text-xs font-bold text-[#1E293B]">{rem.title}</p>
                                <p className="truncate text-[10px] text-[#64748B]">{rem.subtitle}</p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                      {/* Subject-Wise Study Summary */}
                      <div className="mt-4 border-t border-[#EFF6FF] pt-4">
                        <div className="mb-2 flex items-center justify-between">
                          <h3 className="text-xs font-bold uppercase tracking-wide text-[#64748B]">
                            This Week by Subject
                          </h3>
                          <button
                            type="button"
                            onClick={() => setNav('tracker')}
                            className="text-[11px] font-semibold text-[#2563EB] hover:underline"
                          >
                            Details
                          </button>
                        </div>
                        {currentWeekStats.bySubject.length === 0 ? (
                          <p className="text-xs text-[#64748B]">
                            Start a focus session to build your weekly subject breakdown.
                          </p>
                        ) : (
                          <div className="space-y-2">
                            {currentWeekStats.bySubject.slice(0, 4).map(([name, secs]) => {
                              const hrs = secs / 3600;
                              const pct =
                                currentWeekHours > 0 ? Math.min(100, Math.round((hrs / currentWeekHours) * 100)) : 0;
                              return (
                                <div key={name}>
                                  <div className="mb-1 flex items-center justify-between text-xs">
                                    <span className="truncate font-semibold text-[#1E293B]">{name}</span>
                                    <span className="font-mono text-[11px] font-semibold text-[#2563EB] tabular-nums">
                                      {hrs.toFixed(1)} h
                                    </span>
                                  </div>
                                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#EFF6FF]">
                                    <div
                                      className="h-full rounded-full bg-[#2563EB]"
                                      style={{width: `${pct}%`}}
                                    />
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    </section>
                  </div>
                </div>
              </div>
            )}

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
                        filteredTasks.map((task) => (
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
                            <td className="px-4 py-3 text-[#1E293B]">{subjectName(task.subject_id)}</td>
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
                        ))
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
                  {['Pure Mathematics', 'Applied Mathematics', 'Physics', 'ICT'].map((name) => (
                    <div key={name} className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
                      <p className="text-xs font-semibold text-[#64748B]">{name}</p>
                      <p className="mt-2 font-mono text-2xl font-bold text-[#1E293B] tabular-nums">
                        {((weekSummary.bySubject[name] || 0) / 3600).toFixed(2)} h
                      </p>
                    </div>
                  ))}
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

            {/* ==================== ONLINE CLASSES ==================== */}
            {nav === 'classes' && (
              <div className="space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">{t.nav_classes}</h1>
                    <p className="mt-1 text-sm text-[#64748B]">
                      Reusable weekly schedule — classes also appear automatically on your Calendar grid.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setCsvInitialType('online_classes');
                        setNav('csv');
                      }}
                      className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                    >
                      <Upload className="h-4 w-4 text-[#2563EB]" />
                      Import CSV
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowClassForm((v) => !v)}
                      className="inline-flex items-center gap-2 whitespace-nowrap rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                    >
                      <Plus className="h-4 w-4" />
                      Add Class
                    </button>
                  </div>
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
                      className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] md:col-span-3"
                    />
                    <button
                      type="submit"
                      className="rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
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
                        <th className="px-4 py-3">Reminder</th>
                        <th className="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EFF6FF]">
                      {state.classes.map((cls) => (
                        <tr key={cls.id} className="hover:bg-[#F5F8FF]">
                          <td className="px-4 py-3 font-semibold text-[#1E293B]">{cls.day_of_week}</td>
                          <td className="px-4 py-3 font-mono text-xs text-[#64748B] tabular-nums">
                            {cls.start_time}–{cls.end_time}
                          </td>
                          <td className="px-4 py-3 font-medium text-[#1E293B]">{cls.class_name}</td>
                          <td className="px-4 py-3 text-[#1E293B]">{subjectName(cls.subject_id)}</td>
                          <td className="px-4 py-3 text-[#1E293B]">{cls.teacher_name || '—'}</td>
                          <td className="px-4 py-3 text-xs text-[#64748B]">{cls.reminder_minutes} min before</td>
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
                      ))}
                    </tbody>
                  </table>
                </div>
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
