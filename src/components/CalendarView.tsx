import {useMemo, useState, type DragEvent, type FormEvent} from 'react';
import {
  Bell,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  Plus,
  RefreshCw,
  Trash2,
  Video,
  X,
} from 'lucide-react';
import {makeId, todayIso} from '../storage';
import {
  REMINDER_OPTIONS,
  type AppStoreState,
  type CalendarEvent,
  type CalendarEventType,
  type CalendarViewMode,
} from '../types';
import {ConfirmModal} from './ConfirmModal';

const START_HOUR = 5;
const END_HOUR = 23; // 05:00 -> 23:00 (18 hours)
const HOUR_HEIGHT = 54; // px per hour
const HOURS = Array.from({length: END_HOUR - START_HOUR + 1}, (_, i) => START_HOUR + i);
const WEEKDAY_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const WEEKDAY_FULL = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

interface CalendarViewProps {
  state: AppStoreState;
  googleConnected: boolean;
  googleSyncing: boolean;
  googleStatusText: string;
  onSaveEvent: (event: CalendarEvent, syncToGoogle: boolean) => void;
  onDeleteEvent: (event: CalendarEvent) => void;
  onSyncNow: () => void;
  onOpenSettings: () => void;
  labels: {
    title: string;
    day: string;
    week: string;
    month: string;
    today: string;
    addEvent: string;
    syncNow: string;
  };
}

function toIsoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function parseMinutes(hhmm: string): number {
  const [h, m] = hhmm.split(':').map(Number);
  if (Number.isNaN(h) || Number.isNaN(m)) return 9 * 60;
  return h * 60 + m;
}

function formatMinutes(total: number): string {
  const clamped = Math.max(0, Math.min(23 * 60 + 55, total));
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

function getMondayOf(iso: string): Date {
  const d = new Date(`${iso}T00:00:00`);
  const diff = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - diff);
  return d;
}

function eventVisualClass(type: CalendarEventType): string {
  switch (type) {
    case 'class':
      return 'bg-[#2563EB] text-[#FFFFFF] border border-[#1D4ED8] hover:bg-[#1D4ED8]';
    case 'study':
      return 'bg-[#DBEAFE] text-[#1E293B] border border-[#BFDBFE] border-l-[3px] border-l-[#2563EB] hover:bg-[#EFF6FF]';
    case 'revision':
      return 'bg-[#EFF6FF] text-[#1E293B] border border-[#DBEAFE] border-l-[3px] border-l-[#3B82F6] hover:bg-[#DBEAFE]';
    default:
      return 'bg-[#FFFFFF] text-[#1E293B] border border-[#DBEAFE] border-l-[3px] border-l-[#64748B] hover:bg-[#F5F8FF]';
  }
}

function eventTypeLabel(type: CalendarEventType): string {
  switch (type) {
    case 'class':
      return 'Online Class';
    case 'study':
      return 'Study Session';
    case 'revision':
      return 'Revision Task';
    default:
      return 'Scheduled Event';
  }
}

export function CalendarView({
  state,
  googleConnected,
  googleSyncing,
  googleStatusText,
  onSaveEvent,
  onDeleteEvent,
  onSyncNow,
  onOpenSettings,
  labels,
}: CalendarViewProps) {
  const [viewMode, setViewMode] = useState<CalendarViewMode>('week');
  const [anchorDate, setAnchorDate] = useState<string>(todayIso());
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dragOverCell, setDragOverCell] = useState<string | null>(null);

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingEvent, setEditingEvent] = useState<CalendarEvent | null>(null);
  const [formTitle, setFormTitle] = useState('');
  const [formType, setFormType] = useState<CalendarEventType>('study');
  const [formSubject, setFormSubject] = useState(state.subjects[0]?.id ?? '');
  const [formDate, setFormDate] = useState(todayIso());
  const [formStart, setFormStart] = useState('09:00');
  const [formEnd, setFormEnd] = useState('10:30');
  const [formDesc, setFormDesc] = useState('');
  const [formUrl, setFormUrl] = useState('');
  const [formReminder, setFormReminder] = useState<number>(state.settings.default_reminder_minutes ?? 15);
  const [formSyncGoogle, setFormSyncGoogle] = useState<boolean>(state.settings.google_auto_sync);

  // Confirm delete / update modal
  const [pendingDelete, setPendingDelete] = useState<CalendarEvent | null>(null);

  const today = todayIso();
  const subjectName = (id: string) => state.subjects.find((s) => s.id === id)?.name ?? '';

  const weekDays = useMemo(() => {
    const monday = getMondayOf(anchorDate);
    return Array.from({length: 7}, (_, idx) => {
      const d = new Date(monday);
      d.setDate(monday.getDate() + idx);
      return {
        iso: toIsoDate(d),
        short: WEEKDAY_SHORT[idx],
        full: WEEKDAY_FULL[d.getDay()],
        dayNum: d.getDate(),
      };
    });
  }, [anchorDate]);

  const monthCells = useMemo(() => {
    const base = new Date(`${anchorDate}T00:00:00`);
    const first = new Date(base.getFullYear(), base.getMonth(), 1);
    const startOffset = (first.getDay() + 6) % 7;
    const gridStart = new Date(first);
    gridStart.setDate(first.getDate() - startOffset);

    return Array.from({length: 42}, (_, idx) => {
      const d = new Date(gridStart);
      d.setDate(gridStart.getDate() + idx);
      return {
        iso: toIsoDate(d),
        dayNum: d.getDate(),
        inMonth: d.getMonth() === base.getMonth(),
      };
    });
  }, [anchorDate]);

  // Combine saved calendar_events + recurring online classes + timetable slots for any visible date range.
  const allVisibleEventsForDate = (iso: string): CalendarEvent[] => {
    const d = new Date(`${iso}T00:00:00`);
    const dayName = WEEKDAY_FULL[d.getDay()];

    const direct = state.calendar_events.filter((e) => e.date === iso);
    const existingClassSourceIds = new Set(
      direct.filter((e) => e.source_kind === 'class' && e.source_id).map((e) => e.source_id),
    );
    const existingTtSourceIds = new Set(
      direct.filter((e) => e.source_kind === 'session' && e.source_id).map((e) => e.source_id),
    );

    const derivedClasses: CalendarEvent[] = state.classes
      .filter((cls) => cls.day_of_week === dayName && !existingClassSourceIds.has(cls.id))
      .map((cls) => ({
        id: `virt-cls-${cls.id}-${iso}`,
        title: cls.class_name,
        event_type: 'class',
        subject_id: cls.subject_id,
        date: iso,
        start_time: cls.start_time,
        end_time: cls.end_time,
        description: cls.teacher_name ? `Teacher: ${cls.teacher_name}` : 'Weekly online class',
        meeting_url: cls.meeting_url,
        reminder_minutes: cls.reminder_minutes,
        google_event_id: null,
        sync_status: 'local',
        source_kind: 'class',
        source_id: cls.id,
        updated_at: new Date().toISOString(),
      }));

    const derivedTimetable: CalendarEvent[] = state.timetable
      .filter((slot) => slot.day_of_week === dayName && !existingTtSourceIds.has(slot.id))
      .map((slot) => ({
        id: `virt-tt-${slot.id}-${iso}`,
        title: slot.title,
        event_type: 'revision',
        subject_id: slot.subject_id,
        date: iso,
        start_time: slot.start_time,
        end_time: slot.end_time,
        description: slot.notes,
        meeting_url: '',
        reminder_minutes: state.settings.default_reminder_minutes ?? 15,
        google_event_id: null,
        sync_status: 'local',
        source_kind: 'session',
        source_id: slot.id,
        updated_at: new Date().toISOString(),
      }));

    return [...direct, ...derivedClasses, ...derivedTimetable].sort((a, b) =>
      a.start_time.localeCompare(b.start_time),
    );
  };

  const navigatePeriod = (dir: -1 | 1) => {
    const d = new Date(`${anchorDate}T00:00:00`);
    if (viewMode === 'day') {
      d.setDate(d.getDate() + dir);
    } else if (viewMode === 'week') {
      d.setDate(d.getDate() + dir * 7);
    } else {
      d.setMonth(d.getMonth() + dir);
    }
    setAnchorDate(toIsoDate(d));
  };

  const headingLabel = useMemo(() => {
    const d = new Date(`${anchorDate}T00:00:00`);
    if (viewMode === 'day') {
      return d.toLocaleDateString('en-US', {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
        year: 'numeric',
      });
    }
    if (viewMode === 'week') {
      const start = new Date(`${weekDays[0].iso}T00:00:00`);
      const end = new Date(`${weekDays[6].iso}T00:00:00`);
      const sameMonth = start.getMonth() === end.getMonth();
      if (sameMonth) {
        return `${start.toLocaleDateString('en-US', {month: 'long'})} ${start.getDate()}–${end.getDate()}, ${start.getFullYear()}`;
      }
      return `${start.toLocaleDateString('en-US', {month: 'short', day: 'numeric'})} – ${end.toLocaleDateString('en-US', {month: 'short', day: 'numeric', year: 'numeric'})}`;
    }
    return d.toLocaleDateString('en-US', {month: 'long', year: 'numeric'});
  }, [anchorDate, viewMode, weekDays]);

  const openCreateModal = (dateIso: string, hour: number) => {
    setEditingEvent(null);
    setFormTitle('');
    setFormType('study');
    setFormSubject(state.subjects[0]?.id ?? '');
    setFormDate(dateIso);
    setFormStart(`${String(Math.min(22, Math.max(5, hour))).padStart(2, '0')}:00`);
    setFormEnd(`${String(Math.min(23, Math.max(6, hour + 1))).padStart(2, '0')}:00`);
    setFormDesc('');
    setFormUrl('');
    setFormReminder(state.settings.default_reminder_minutes ?? 15);
    setFormSyncGoogle(googleConnected && state.settings.google_auto_sync);
    setModalOpen(true);
  };

  const openEditModal = (ev: CalendarEvent) => {
    setEditingEvent(ev);
    setFormTitle(ev.title);
    setFormType(ev.event_type);
    setFormSubject(ev.subject_id || state.subjects[0]?.id || '');
    setFormDate(ev.date);
    setFormStart(ev.start_time);
    setFormEnd(ev.end_time);
    setFormDesc(ev.description);
    setFormUrl(ev.meeting_url);
    setFormReminder(ev.reminder_minutes ?? state.settings.default_reminder_minutes ?? 15);
    setFormSyncGoogle(googleConnected && (Boolean(ev.google_event_id) || state.settings.google_auto_sync));
    setModalOpen(true);
  };

  const handleSubmitModal = (e: FormEvent) => {
    e.preventDefault();
    if (!formTitle.trim()) return;

    const isVirtual = editingEvent?.id.startsWith('virt-');
    const id = editingEvent && !isVirtual ? editingEvent.id : makeId('cal');
    const startMins = parseMinutes(formStart);
    const endMins = parseMinutes(formEnd);
    const safeEnd = endMins <= startMins ? formatMinutes(startMins + 60) : formEnd;

    const saved: CalendarEvent = {
      id,
      title: formTitle.trim(),
      event_type: formType,
      subject_id: formSubject,
      date: formDate,
      start_time: formStart,
      end_time: safeEnd,
      description: formDesc.trim(),
      meeting_url: formUrl.trim(),
      reminder_minutes: formReminder > 0 ? formReminder : null,
      google_event_id: editingEvent && !isVirtual ? editingEvent.google_event_id : null,
      sync_status: formSyncGoogle
        ? googleConnected
          ? 'pending'
          : 'pending'
        : editingEvent?.sync_status === 'synced'
          ? 'synced'
          : 'local',
      source_kind: editingEvent?.source_kind ?? 'manual',
      source_id: editingEvent?.source_id ?? null,
      updated_at: new Date().toISOString(),
    };

    onSaveEvent(saved, formSyncGoogle);
    setModalOpen(false);
  };

  const handleRequestDelete = (ev: CalendarEvent) => {
    if (ev.id.startsWith('virt-')) {
      setModalOpen(false);
      return;
    }
    if (ev.google_event_id) {
      setPendingDelete(ev);
    } else {
      onDeleteEvent(ev);
      setModalOpen(false);
    }
  };

  const handleDragStart = (e: DragEvent<HTMLButtonElement>, ev: CalendarEvent) => {
    if (ev.id.startsWith('virt-')) {
      e.preventDefault();
      return;
    }
    setDraggingId(ev.id);
    e.dataTransfer.setData('text/plain', ev.id);
    e.dataTransfer.effectAllowed = 'move';
  };

  const handleDropOnCell = (e: DragEvent<HTMLDivElement>, dateIso: string, hour: number) => {
    e.preventDefault();
    const id = e.dataTransfer.getData('text/plain') || draggingId;
    setDraggingId(null);
    setDragOverCell(null);
    if (!id) return;

    const existing = state.calendar_events.find((item) => item.id === id);
    if (!existing) return;

    const duration = Math.max(30, parseMinutes(existing.end_time) - parseMinutes(existing.start_time));
    const newStartMins = hour * 60;
    const newEndMins = Math.min(23 * 60 + 55, newStartMins + duration);

    const moved: CalendarEvent = {
      ...existing,
      date: dateIso,
      start_time: formatMinutes(newStartMins),
      end_time: formatMinutes(newEndMins),
      sync_status: existing.google_event_id || state.settings.google_auto_sync ? 'pending' : 'local',
      updated_at: new Date().toISOString(),
    };
    onSaveEvent(moved, Boolean(existing.google_event_id) && googleConnected);
  };

  const now = new Date();
  const nowMinutes = now.getHours() * 60 + now.getMinutes();
  const nowLineTop = ((nowMinutes - START_HOUR * 60) / 60) * HOUR_HEIGHT;
  const showNowLine = nowMinutes >= START_HOUR * 60 && nowMinutes <= (END_HOUR + 1) * 60;

  const displayedDays =
    viewMode === 'day'
      ? [
          {
            iso: anchorDate,
            short: WEEKDAY_SHORT[(new Date(`${anchorDate}T00:00:00`).getDay() + 6) % 7],
            full: WEEKDAY_FULL[new Date(`${anchorDate}T00:00:00`).getDay()],
            dayNum: new Date(`${anchorDate}T00:00:00`).getDate(),
          },
        ]
      : weekDays;

  return (
    <div className="flex flex-col gap-4">
      {/* Centered Day / Week / Month Pill Bar matching Screenshot 2 */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-medium text-[#64748B]">
          <span>{googleStatusText}</span>
          {state.calendar_sync_queue.length > 0 && (
            <span className="rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-2.5 py-0.5 text-[11px] font-semibold text-[#2563EB]">
              {state.calendar_sync_queue.length} queued
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {(
            [
              ['day', labels.day],
              ['week', labels.week],
              ['month', labels.month],
            ] as const
          ).map(([mode, text]) => (
            <button
              key={mode}
              type="button"
              onClick={() => setViewMode(mode)}
              className={`rounded-full px-5 py-1.5 text-xs font-semibold transition-colors ${
                viewMode === mode
                  ? 'bg-[#2563EB] text-[#FFFFFF]'
                  : 'border border-[#DBEAFE] bg-[#EFF6FF] text-[#2563EB] hover:bg-[#DBEAFE]'
              }`}
            >
              {text}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          {googleConnected ? (
            <button
              type="button"
              onClick={onSyncNow}
              disabled={googleSyncing}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-3.5 py-1.5 text-xs font-semibold text-[#2563EB] transition-colors hover:bg-[#DBEAFE] disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${googleSyncing ? 'animate-spin' : ''}`} />
              <span>{googleSyncing ? 'Syncing...' : labels.syncNow}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onOpenSettings}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-1.5 text-xs font-semibold text-[#2563EB] transition-colors hover:bg-[#EFF6FF]"
            >
              <Bell className="h-3.5 w-3.5" />
              <span>Connect Google</span>
            </button>
          )}
        </div>
      </div>

      {/* Main White Calendar Card Header: "This week" + Circular "+" + "< Date >" */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-t-[22px] border border-b-0 border-[#DBEAFE] bg-[#FFFFFF] px-6 pt-5 pb-3 card-shadow">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-bold tracking-tight text-[#2563EB]">
            {viewMode === 'week' ? 'This week' : labels.title}
          </h1>
          <span className="rounded-full bg-[#EFF6FF] px-2.5 py-0.5 text-[11px] font-semibold text-[#64748B]">
            {headingLabel}
          </span>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => openCreateModal(anchorDate, 9)}
            aria-label={labels.addEvent}
            title={labels.addEvent}
            className="flex h-8 w-8 items-center justify-center rounded-full bg-[#2563EB] text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8]"
          >
            <Plus className="h-4 w-4" />
          </button>

          <div className="flex items-center gap-1 text-sm font-medium text-[#1E293B]">
            <button
              type="button"
              onClick={() => navigatePeriod(-1)}
              aria-label="Previous"
              className="rounded-full p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setAnchorDate(today)}
              className="rounded-full px-2.5 py-1 text-xs font-semibold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              {labels.today}
            </button>
            <button
              type="button"
              onClick={() => navigatePeriod(1)}
              aria-label="Next"
              className="rounded-full p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Legend Bar */}
      <div className="-mt-4 flex flex-wrap items-center gap-4 border-x border-[#DBEAFE] bg-[#FFFFFF] px-6 pb-3 text-[11px] text-[#64748B]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-[#2563EB]" />
          Online Class
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm border border-[#2563EB] bg-[#DBEAFE]" />
          Study Session
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm border border-[#3B82F6] bg-[#EFF6FF]" />
          Revision Task
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm border border-[#64748B] bg-[#FFFFFF]" />
          Other / Google Event
        </span>
      </div>

      {/* MAIN CALENDAR SURFACE */}
      <div className="-mt-4">
      {viewMode !== 'month' ? (
        <div className="overflow-hidden rounded-b-[22px] border border-t-0 border-[#DBEAFE] bg-[#FFFFFF] card-shadow">
          <div className="overflow-x-auto">
            <div className={viewMode === 'week' ? 'min-w-[820px]' : 'w-full'}>
              {/* Column Day Headers */}
              <div
                className="grid border-b border-[#DBEAFE] bg-[#F5F8FF]"
                style={{
                  gridTemplateColumns:
                    viewMode === 'week' ? '64px repeat(7, minmax(0, 1fr))' : '64px minmax(0, 1fr)',
                }}
              >
                <div className="border-r border-[#DBEAFE] px-2 py-3 text-center text-[11px] font-semibold text-[#64748B]">
                  TIME
                </div>
                {displayedDays.map((day) => {
                  const isToday = day.iso === today;
                  return (
                    <div
                      key={day.iso}
                      className={`flex flex-col items-center justify-center border-r border-[#DBEAFE] py-2.5 last:border-r-0 ${
                        isToday ? 'bg-[#EFF6FF]' : ''
                      }`}
                    >
                      <span
                        className={`text-[11px] font-semibold uppercase tracking-wide ${
                          isToday ? 'text-[#2563EB]' : 'text-[#64748B]'
                        }`}
                      >
                        {viewMode === 'day' ? day.full : day.short}
                      </span>
                      <span
                        className={`mt-1 flex h-7 w-7 items-center justify-center rounded-full text-sm font-bold tabular-nums ${
                          isToday ? 'bg-[#2563EB] text-[#FFFFFF]' : 'text-[#1E293B]'
                        }`}
                      >
                        {day.dayNum}
                      </span>
                    </div>
                  );
                })}
              </div>

              {/* Scrollable Hourly Grid */}
              <div className="max-h-[620px] overflow-y-auto">
                <div
                  className="relative grid"
                  style={{
                    gridTemplateColumns:
                      viewMode === 'week' ? '64px repeat(7, minmax(0, 1fr))' : '64px minmax(0, 1fr)',
                    height: `${HOURS.length * HOUR_HEIGHT}px`,
                  }}
                >
                  {/* Time Labels Gutter */}
                  <div className="relative border-r border-[#DBEAFE] bg-[#F5F8FF]/60">
                    {HOURS.map((hour, i) => (
                      <div
                        key={hour}
                        style={{top: `${i * HOUR_HEIGHT}px`, height: `${HOUR_HEIGHT}px`}}
                        className="absolute inset-x-0 flex items-start justify-center pr-1 pt-1 font-mono text-[11px] font-medium text-[#64748B] tabular-nums"
                      >
                        {String(hour).padStart(2, '0')}:00
                      </div>
                    ))}
                  </div>

                  {/* Day Columns */}
                  {displayedDays.map((day) => {
                    const isToday = day.iso === today;
                    const events = allVisibleEventsForDate(day.iso);

                    return (
                      <div
                        key={day.iso}
                        className={`relative border-r border-[#DBEAFE] last:border-r-0 ${
                          isToday ? 'bg-[#F5F8FF]/45' : 'bg-[#FFFFFF]'
                        }`}
                      >
                        {/* Hour Drop/Click Slots */}
                        {HOURS.map((hour, i) => {
                          const cellKey = `${day.iso}-${hour}`;
                          const isOver = dragOverCell === cellKey;
                          return (
                            <div
                              key={hour}
                              style={{top: `${i * HOUR_HEIGHT}px`, height: `${HOUR_HEIGHT}px`}}
                              onClick={() => openCreateModal(day.iso, hour)}
                              onDragOver={(e) => {
                                e.preventDefault();
                                setDragOverCell(cellKey);
                              }}
                              onDragLeave={() => {
                                if (dragOverCell === cellKey) setDragOverCell(null);
                              }}
                              onDrop={(e) => handleDropOnCell(e, day.iso, hour)}
                              className={`absolute inset-x-0 cursor-pointer border-b border-[#EFF6FF] transition-colors ${
                                isOver ? 'bg-[#DBEAFE]/70' : 'hover:bg-[#EFF6FF]/60'
                              }`}
                            />
                          );
                        })}

                        {/* Current Time Line */}
                        {isToday && showNowLine && (
                          <div
                            style={{top: `${nowLineTop}px`}}
                            className="pointer-events-none absolute inset-x-0 z-10 flex items-center"
                          >
                            <span className="-ml-1 h-2 w-2 rounded-full bg-[#2563EB]" />
                            <div className="h-[2px] flex-1 bg-[#2563EB]" />
                          </div>
                        )}

                        {/* Event Blocks Positioned Strictly by Start/End Time */}
                        {events.map((ev) => {
                          const startMins = Math.max(START_HOUR * 60, parseMinutes(ev.start_time));
                          const endMins = Math.min((END_HOUR + 1) * 60, Math.max(startMins + 30, parseMinutes(ev.end_time)));
                          const top = ((startMins - START_HOUR * 60) / 60) * HOUR_HEIGHT;
                          const height = Math.max(26, ((endMins - startMins) / 60) * HOUR_HEIGHT - 2);
                          const isClass = ev.event_type === 'class';
                          const isDraggable = !ev.id.startsWith('virt-');

                          return (
                            <button
                              key={ev.id}
                              type="button"
                              draggable={isDraggable}
                              onDragStart={(e) => handleDragStart(e, ev)}
                              onClick={(e) => {
                                e.stopPropagation();
                                openEditModal(ev);
                              }}
                              style={{top: `${top}px`, height: `${height}px`}}
                              title={`${ev.title} (${ev.start_time}–${ev.end_time})${isDraggable ? ' — Drag to reschedule' : ''}`}
                              className={`absolute inset-x-1 z-20 flex flex-col overflow-hidden rounded-lg px-2 py-1 text-left transition-colors ${eventVisualClass(
                                ev.event_type,
                              )} ${isDraggable ? 'cursor-grab active:cursor-grabbing' : 'cursor-pointer'}`}
                            >
                              <div className="flex items-center justify-between gap-1">
                                <span className="truncate text-[11px] font-bold leading-tight">{ev.title}</span>
                                {ev.google_event_id && (
                                  <span
                                    className={`shrink-0 rounded px-1 text-[9px] font-bold ${
                                      isClass ? 'bg-[#FFFFFF]/20 text-[#FFFFFF]' : 'bg-[#FFFFFF] text-[#2563EB]'
                                    }`}
                                  >
                                    G
                                  </span>
                                )}
                              </div>
                              <div
                                className={`mt-0.5 flex items-center gap-1 truncate font-mono text-[10px] tabular-nums ${
                                  isClass ? 'text-[#EFF6FF]' : 'text-[#64748B]'
                                }`}
                              >
                                <Clock className="h-2.5 w-2.5 shrink-0" />
                                <span>
                                  {ev.start_time}–{ev.end_time}
                                </span>
                              </div>
                              {height >= 54 && (
                                <div
                                  className={`mt-0.5 truncate text-[10px] ${
                                    isClass ? 'text-[#DBEAFE]' : 'text-[#64748B]'
                                  }`}
                                >
                                  {subjectName(ev.subject_id) || ev.description}
                                </div>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : (
        /* MONTH VIEW */
        <div className="overflow-hidden rounded-b-[22px] border border-t-0 border-[#DBEAFE] bg-[#FFFFFF] card-shadow">
          <div className="grid grid-cols-7 border-b border-[#DBEAFE] bg-[#F5F8FF]">
            {WEEKDAY_SHORT.map((day) => (
              <div
                key={day}
                className="border-r border-[#DBEAFE] py-2.5 text-center text-xs font-semibold text-[#64748B] last:border-r-0"
              >
                {day}
              </div>
            ))}
          </div>
          <div className="grid grid-cols-7">
            {monthCells.map((cell) => {
              const isToday = cell.iso === today;
              const events = allVisibleEventsForDate(cell.iso);
              return (
                <div
                  key={cell.iso}
                  onClick={() => openCreateModal(cell.iso, 9)}
                  className={`min-h-[108px] cursor-pointer border-b border-r border-[#EFF6FF] p-2 transition-colors hover:bg-[#F5F8FF] ${
                    cell.inMonth ? 'bg-[#FFFFFF]' : 'bg-[#F5F8FF]/55'
                  }`}
                >
                  <div className="mb-1 flex items-center justify-between">
                    <span
                      className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold tabular-nums ${
                        isToday
                          ? 'bg-[#2563EB] text-[#FFFFFF]'
                          : cell.inMonth
                            ? 'text-[#1E293B]'
                            : 'text-[#64748B]/70'
                      }`}
                    >
                      {cell.dayNum}
                    </span>
                    {events.length > 0 && (
                      <span className="text-[10px] font-semibold text-[#2563EB]">{events.length}</span>
                    )}
                  </div>
                  <div className="space-y-1">
                    {events.slice(0, 3).map((ev) => (
                      <button
                        key={ev.id}
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          openEditModal(ev);
                        }}
                        className={`block w-full truncate rounded px-1.5 py-0.5 text-left text-[10px] font-semibold ${eventVisualClass(
                          ev.event_type,
                        )}`}
                      >
                        {ev.start_time} {ev.title}
                      </button>
                    ))}
                    {events.length > 3 && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setAnchorDate(cell.iso);
                          setViewMode('day');
                        }}
                        className="text-[10px] font-semibold text-[#2563EB] hover:underline"
                      >
                        +{events.length - 3} more
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
      </div>

      {/* ADD / EDIT EVENT MODAL */}
      {modalOpen && (
        <div
          className="fixed inset-0 z-40 flex items-center justify-center bg-[#1E293B]/35 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-lg rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-6 app-shell-shadow">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-[#1E293B]">
                  {editingEvent && !editingEvent.id.startsWith('virt-') ? 'Edit Calendar Event' : 'Add Calendar Event'}
                </h2>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  {editingEvent?.id.startsWith('virt-')
                    ? 'Recurring schedule item — saving creates a customizable event that can sync to Google Calendar.'
                    : editingEvent?.google_event_id
                      ? 'Linked with your Google Calendar event.'
                      : 'Saved locally and ready for Google Calendar reminders.'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSubmitModal} className="mt-4 space-y-3.5">
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Event Title *</label>
                <input
                  required
                  value={formTitle}
                  onChange={(e) => setFormTitle(e.target.value)}
                  placeholder="e.g., Physics Mechanics Paper Discussion"
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-[#64748B]">Event Type</label>
                  <select
                    value={formType}
                    onChange={(e) => setFormType(e.target.value as CalendarEventType)}
                    className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                  >
                    <option value="study">{eventTypeLabel('study')}</option>
                    <option value="class">{eventTypeLabel('class')}</option>
                    <option value="revision">{eventTypeLabel('revision')}</option>
                    <option value="other">{eventTypeLabel('other')}</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#64748B]">Subject</label>
                  <select
                    value={formSubject}
                    onChange={(e) => setFormSubject(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                  >
                    <option value="">General</option>
                    {state.subjects.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[#64748B]">Date</label>
                  <input
                    type="date"
                    required
                    value={formDate}
                    onChange={(e) => setFormDate(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#64748B]">Start Time</label>
                  <input
                    type="time"
                    required
                    value={formStart}
                    onChange={(e) => setFormStart(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#64748B]">End Time</label>
                  <input
                    type="time"
                    required
                    value={formEnd}
                    onChange={(e) => setFormEnd(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-[#64748B]">
                    Phone Reminder (via Google Calendar)
                  </label>
                  <select
                    value={formReminder}
                    onChange={(e) => setFormReminder(Number(e.target.value))}
                    className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                  >
                    {REMINDER_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#64748B]">Meeting URL (optional)</label>
                  <div className="relative mt-1">
                    <Video className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#64748B]" />
                    <input
                      value={formUrl}
                      onChange={(e) => setFormUrl(e.target.value)}
                      placeholder="https://meet.google.com/..."
                      className="w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] py-2 pl-9 pr-3 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                    />
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Description / Notes</label>
                <textarea
                  rows={2}
                  value={formDesc}
                  onChange={(e) => setFormDesc(e.target.value)}
                  placeholder="Optional topic notes or homework reminders..."
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                />
              </div>

              {formUrl && formUrl.startsWith('http') && (
                <a
                  href={formUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] hover:underline"
                >
                  Open Meeting Link <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}

              <label className="flex items-center gap-2 rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-3 py-2.5 text-xs font-medium text-[#1E293B]">
                <input
                  type="checkbox"
                  checked={formSyncGoogle}
                  onChange={(e) => setFormSyncGoogle(e.target.checked)}
                  className="h-4 w-4 accent-[#2563EB]"
                />
                {googleConnected
                  ? 'Sync this event & phone reminder to Google Calendar'
                  : 'Queue this event to sync automatically once Google Calendar is connected'}
              </label>

              <div className="flex items-center justify-between pt-2">
                <div>
                  {editingEvent && !editingEvent.id.startsWith('virt-') && (
                    <button
                      type="button"
                      onClick={() => handleRequestDelete(editingEvent)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setModalOpen(false)}
                    className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-4 py-2 text-sm font-medium text-[#1E293B] hover:bg-[#EFF6FF]"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
                  >
                    Save Event
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Explicit Confirmation Modal before deleting a Google Calendar event */}
      <ConfirmModal
        open={Boolean(pendingDelete)}
        title="Delete event from Google Calendar?"
        description={`"${pendingDelete?.title ?? ''}" is synced with your Google Calendar. Deleting it will permanently remove the event from both A/L Study Manager and your Google Calendar.`}
        confirmLabel="Delete from Both"
        cancelLabel="Cancel"
        onCancel={() => setPendingDelete(null)}
        onConfirm={() => {
          if (pendingDelete) {
            onDeleteEvent(pendingDelete);
          }
          setPendingDelete(null);
          setModalOpen(false);
        }}
      />
    </div>
  );
}
