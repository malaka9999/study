import type {CalendarEvent, CalendarEventType} from '../types';

const CALENDAR_API_BASE = 'https://www.googleapis.com/calendar/v3/calendars/primary/events';

export class GoogleApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'GoogleApiError';
    this.status = status;
  }
}

interface GoogleCalendarDateTime {
  dateTime?: string;
  date?: string;
  timeZone?: string;
}

interface GoogleCalendarEventResource {
  id: string;
  summary?: string;
  description?: string;
  location?: string;
  start?: GoogleCalendarDateTime;
  end?: GoogleCalendarDateTime;
  status?: string;
  reminders?: {
    useDefault?: boolean;
    overrides?: Array<{method: 'popup' | 'email'; minutes: number}>;
  };
  extendedProperties?: {
    private?: Record<string, string>;
  };
}

function getLocalTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Colombo';
  } catch {
    return 'Asia/Colombo';
  }
}

function buildDateTimeIso(dateStr: string, timeStr: string): string {
  const safeTime = /^\d{2}:\d{2}$/.test(timeStr) ? timeStr : '09:00';
  const local = new Date(`${dateStr}T${safeTime}:00`);
  if (Number.isNaN(local.getTime())) {
    return new Date().toISOString();
  }
  return local.toISOString();
}

function parseLocalDate(isoOrDate: GoogleCalendarDateTime | undefined): {date: string; time: string} {
  if (!isoOrDate) return {date: '', time: '09:00'};
  if (isoOrDate.dateTime) {
    const dt = new Date(isoOrDate.dateTime);
    if (!Number.isNaN(dt.getTime())) {
      const y = dt.getFullYear();
      const m = String(dt.getMonth() + 1).padStart(2, '0');
      const d = String(dt.getDate()).padStart(2, '0');
      const hh = String(dt.getHours()).padStart(2, '0');
      const mm = String(dt.getMinutes()).padStart(2, '0');
      return {date: `${y}-${m}-${d}`, time: `${hh}:${mm}`};
    }
  }
  if (isoOrDate.date) {
    return {date: isoOrDate.date, time: '08:00'};
  }
  return {date: '', time: '09:00'};
}

async function parseError(res: Response): Promise<GoogleApiError> {
  let msg = `Google Calendar API error (${res.status})`;
  try {
    const body = (await res.json()) as {error?: {message?: string}};
    if (body?.error?.message) {
      msg = body.error.message;
    }
  } catch {
    // Keep generic message
  }
  return new GoogleApiError(msg, res.status);
}

function formatGooglePayload(event: CalendarEvent, subjectName: string): Record<string, unknown> {
  const tz = getLocalTimeZone();
  const lines: string[] = [];
  if (subjectName) lines.push(`Subject: ${subjectName}`);
  lines.push(`Type: ${event.event_type}`);
  if (event.meeting_url) lines.push(`Meeting URL: ${event.meeting_url}`);
  if (event.description) lines.push('', event.description);

  const reminderMinutes =
    typeof event.reminder_minutes === 'number' && event.reminder_minutes > 0
      ? event.reminder_minutes
      : null;

  return {
    summary: subjectName ? `${event.title} (${subjectName})` : event.title,
    description: lines.join('\n'),
    location: event.meeting_url || undefined,
    start: {
      dateTime: buildDateTimeIso(event.date, event.start_time),
      timeZone: tz,
    },
    end: {
      dateTime: buildDateTimeIso(event.date, event.end_time),
      timeZone: tz,
    },
    reminders: reminderMinutes
      ? {
          useDefault: false,
          overrides: [{method: 'popup', minutes: reminderMinutes}],
        }
      : {useDefault: true},
    extendedProperties: {
      private: {
        alStudyManagerId: event.id,
        alEventType: event.event_type,
        alSubjectId: event.subject_id || '',
        alMeetingUrl: event.meeting_url || '',
      },
    },
  };
}

export async function findGoogleEventByLocalId(
  accessToken: string,
  localEventId: string,
): Promise<string | null> {
  const params = new URLSearchParams({
    privateExtendedProperty: `alStudyManagerId=${localEventId}`,
    singleEvents: 'true',
    showDeleted: 'false',
    maxResults: '5',
  });
  const res = await fetch(`${CALENDAR_API_BASE}?${params.toString()}`, {
    headers: {Authorization: `Bearer ${accessToken}`},
  });
  if (!res.ok) throw await parseError(res);
  const data = (await res.json()) as {items?: GoogleCalendarEventResource[]};
  const match = data.items?.find((item) => item.status !== 'cancelled');
  return match?.id ?? null;
}

export async function upsertGoogleEvent(
  accessToken: string,
  event: CalendarEvent,
  subjectName: string,
): Promise<{googleEventId: string}> {
  const payload = formatGooglePayload(event, subjectName);

  // Deduplication safeguard: reuse existing Google event ID or look up by privateExtendedProperty.
  let targetId = event.google_event_id;
  if (!targetId) {
    targetId = await findGoogleEventByLocalId(accessToken, event.id);
  }

  if (targetId) {
    const patchRes = await fetch(`${CALENDAR_API_BASE}/${encodeURIComponent(targetId)}`, {
      method: 'PATCH',
      headers: {
        Authorization: `Bearer ${accessToken}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    });
    if (patchRes.status === 404 || patchRes.status === 410) {
      targetId = null; // Recreate below if removed remotely
    } else if (!patchRes.ok) {
      throw await parseError(patchRes);
    } else {
      const updated = (await patchRes.json()) as GoogleCalendarEventResource;
      return {googleEventId: updated.id};
    }
  }

  const createRes = await fetch(CALENDAR_API_BASE, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${accessToken}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });
  if (!createRes.ok) throw await parseError(createRes);
  const created = (await createRes.json()) as GoogleCalendarEventResource;
  return {googleEventId: created.id};
}

export async function deleteGoogleEvent(
  accessToken: string,
  googleEventId: string,
): Promise<void> {
  const res = await fetch(`${CALENDAR_API_BASE}/${encodeURIComponent(googleEventId)}`, {
    method: 'DELETE',
    headers: {Authorization: `Bearer ${accessToken}`},
  });
  // Treat already-deleted events as resolved.
  if (res.status === 404 || res.status === 410 || res.status === 204 || res.ok) {
    return;
  }
  throw await parseError(res);
}

export async function fetchGoogleCalendarEvents(
  accessToken: string,
  timeMinIso: string,
  timeMaxIso: string,
): Promise<CalendarEvent[]> {
  const params = new URLSearchParams({
    timeMin: timeMinIso,
    timeMax: timeMaxIso,
    singleEvents: 'true',
    orderBy: 'startTime',
    maxResults: '250',
  });
  const res = await fetch(`${CALENDAR_API_BASE}?${params.toString()}`, {
    headers: {Authorization: `Bearer ${accessToken}`},
  });
  if (!res.ok) throw await parseError(res);
  const data = (await res.json()) as {items?: GoogleCalendarEventResource[]};
  const nowIso = new Date().toISOString();

  return (data.items ?? [])
    .filter((item) => item.status !== 'cancelled' && item.id)
    .map((item) => {
      const start = parseLocalDate(item.start);
      const end = parseLocalDate(item.end);
      const priv = item.extendedProperties?.private ?? {};
      const eventType = (['class', 'study', 'revision', 'other'].includes(priv.alEventType ?? '')
        ? priv.alEventType
        : 'other') as CalendarEventType;
      const reminderOverride = item.reminders?.overrides?.find((o) => o.method === 'popup')?.minutes;

      return {
        id: priv.alStudyManagerId || `gcal-${item.id}`,
        title: item.summary || 'Untitled Event',
        event_type: eventType,
        subject_id: priv.alSubjectId || '',
        date: start.date,
        start_time: start.time,
        end_time: end.date === start.date ? end.time : '23:59',
        description: item.description || '',
        meeting_url: priv.alMeetingUrl || (item.location?.startsWith('http') ? item.location : ''),
        reminder_minutes: typeof reminderOverride === 'number' ? reminderOverride : null,
        google_event_id: item.id,
        sync_status: 'synced' as const,
        source_kind: priv.alStudyManagerId ? ('manual' as const) : ('google' as const),
        source_id: null,
        updated_at: nowIso,
      };
    })
    .filter((e) => Boolean(e.date));
}
