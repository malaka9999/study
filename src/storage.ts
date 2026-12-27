import {DEFAULT_HOME_WIDGETS, type AppStoreState, type CalendarEvent} from './types';

const STORAGE_KEY = 'al_study_manager_state_v1';

export function todayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function addDaysIso(baseIso: string, delta: number): string {
  const d = new Date(`${baseIso}T00:00:00`);
  d.setDate(d.getDate() + delta);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export function makeId(prefix: string): string {
  const rand = Math.random().toString(16).slice(2, 10);
  return `${prefix}-${rand}`;
}

function createDefaultCalendarEvents(today: string, nowIso: string): CalendarEvent[] {
  const d = new Date(`${today}T00:00:00`);
  const dow = (d.getDay() + 6) % 7; // Mon=0
  const monDate = new Date(d);
  monDate.setDate(d.getDate() - dow);

  const dayIso = (offsetFromMon: number) => {
    const x = new Date(monDate);
    x.setDate(monDate.getDate() + offsetFromMon);
    return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`;
  };

  return [
    {
      id: 'cal-seed-01',
      title: 'Pure Maths Calculus Focus',
      event_type: 'study',
      subject_id: 'subj-pure-math',
      date: dayIso(0),
      start_time: '07:00',
      end_time: '09:00',
      description: 'Differentiation & Integration set 04',
      meeting_url: '',
      reminder_minutes: 15,
      google_event_id: null,
      sync_status: 'local',
      source_kind: 'manual',
      source_id: null,
      updated_at: nowIso,
    },
    {
      id: 'cal-seed-02',
      title: 'Physics Mechanics Revision',
      event_type: 'revision',
      subject_id: 'subj-physics',
      date: dayIso(1),
      start_time: '16:00',
      end_time: '18:00',
      description: '2022–2023 MCQ review and error notes',
      meeting_url: '',
      reminder_minutes: 30,
      google_event_id: null,
      sync_status: 'local',
      source_kind: 'manual',
      source_id: null,
      updated_at: nowIso,
    },
    {
      id: 'cal-seed-03',
      title: 'ICT SQL & Normalization',
      event_type: 'study',
      subject_id: 'subj-ict',
      date: dayIso(2),
      start_time: '18:30',
      end_time: '20:00',
      description: '1NF, 2NF, 3NF and ER diagram practice',
      meeting_url: '',
      reminder_minutes: 10,
      google_event_id: null,
      sync_status: 'local',
      source_kind: 'manual',
      source_id: null,
      updated_at: nowIso,
    },
    {
      id: 'cal-seed-04',
      title: 'Applied Maths Statics Set',
      event_type: 'revision',
      subject_id: 'subj-applied-math',
      date: dayIso(3),
      start_time: '08:00',
      end_time: '10:00',
      description: 'Equilibrium problems & past structured Qs',
      meeting_url: '',
      reminder_minutes: 15,
      google_event_id: null,
      sync_status: 'local',
      source_kind: 'manual',
      source_id: null,
      updated_at: nowIso,
    },
    {
      id: 'cal-seed-05',
      title: 'Today Evening Review Block',
      event_type: 'study',
      subject_id: 'subj-physics',
      date: today,
      start_time: '19:00',
      end_time: '20:30',
      description: 'Quick formula sheet and short notes review',
      meeting_url: '',
      reminder_minutes: 15,
      google_event_id: null,
      sync_status: 'local',
      source_kind: 'manual',
      source_id: null,
      updated_at: nowIso,
    },
  ];
}

export function createInitialState(): AppStoreState {
  const today = todayIso();
  const nowIso = new Date().toISOString();

  return {
    subjects: [
      {
        id: 'subj-pure-math',
        name: 'Pure Mathematics',
        parent_group: 'Combined Mathematics',
        color_hex: '#2563EB',
        sort_order: 1,
      },
      {
        id: 'subj-applied-math',
        name: 'Applied Mathematics',
        parent_group: 'Combined Mathematics',
        color_hex: '#8B5CF6',
        sort_order: 2,
      },
      {
        id: 'subj-physics',
        name: 'Physics',
        parent_group: '',
        color_hex: '#14B8A6',
        sort_order: 3,
      },
      {
        id: 'subj-ict',
        name: 'ICT',
        parent_group: '',
        color_hex: '#F59E0B',
        sort_order: 4,
      },
    ],
    tasks: [
      {
        id: 'task-demo-01',
        subject_id: 'subj-pure-math',
        title: 'Differentiation & Integration set 04',
        description: 'Complete structured questions 1 to 10 (ගැටළු 1-10 විසඳන්න)',
        task_date: today,
        priority: 'High',
        is_completed: false,
        reminder_time: '17:30',
        created_at: nowIso,
        updated_at: nowIso,
        google_event_id: null,
      },
      {
        id: 'task-demo-02',
        subject_id: 'subj-physics',
        title: 'Mechanics past paper MCQs',
        description: '2022–2023 MCQ review and error notes',
        task_date: today,
        priority: 'Medium',
        is_completed: true,
        reminder_time: '09:00',
        created_at: nowIso,
        updated_at: nowIso,
        google_event_id: null,
      },
      {
        id: 'task-demo-03',
        subject_id: 'subj-ict',
        title: 'SQL normalization revision',
        description: 'Review 1NF, 2NF, 3NF and ER diagrams',
        task_date: today,
        priority: 'Medium',
        is_completed: false,
        reminder_time: '20:00',
        created_at: nowIso,
        updated_at: nowIso,
        google_event_id: null,
      },
    ],
    classes: [
      {
        id: 'cls-demo-01',
        class_name: 'Combined Maths Theory',
        subject_id: 'subj-pure-math',
        teacher_name: 'Mr. Perera',
        day_of_week: 'Saturday',
        start_time: '08:00',
        end_time: '11:00',
        meeting_url: 'https://zoom.us',
        recording_url: '',
        reminder_minutes: 15,
        google_event_id: null,
      },
      {
        id: 'cls-demo-02',
        class_name: 'Physics Paper Class',
        subject_id: 'subj-physics',
        teacher_name: 'Mr. Wijesinghe',
        day_of_week: 'Sunday',
        start_time: '14:00',
        end_time: '17:00',
        meeting_url: 'https://meet.google.com',
        recording_url: '',
        reminder_minutes: 20,
        google_event_id: null,
      },
    ],
    timetable: [
      {
        id: 'tt-demo-01',
        day_of_week: 'Monday',
        start_time: '05:30',
        end_time: '07:00',
        subject_id: 'subj-applied-math',
        title: 'Applied Maths morning practice',
        notes: 'Statics and equilibrium problems',
      },
    ],
    calendar_events: createDefaultCalendarEvents(today, nowIso),
    calendar_sync_queue: [],
    papers: [
      {
        id: 'pap-past-2023',
        category: 'past',
        subject_id: 'subj-physics',
        paper_name: 'G.C.E. A/L Physics Past Paper',
        year: 2023,
        paper_number: 'Paper I (MCQ)',
        teacher_name: '',
        date_received: '',
        pdf_name: 'Physics_2023_Paper1.pdf',
        status: 'Completed',
        marks_obtained: 44,
        notes: 'Review optics Q32-Q35 (දෘෂ්ටි විද්‍යාව)',
      },
      {
        id: 'pap-tch-001',
        category: 'teacher',
        subject_id: 'subj-ict',
        paper_name: 'Database & Networking Mock Paper',
        year: null,
        paper_number: '',
        teacher_name: 'Ms. Jayawardena',
        date_received: today,
        pdf_name: 'ICT_Mock_Paper_03.pdf',
        status: 'In Progress',
        marks_obtained: null,
        notes: 'Finish subnetting section',
      },
    ],
    practice_questions: [],
    daily_practice_items: [],
    practice_history: [],
    syllabus_ticks: {},
    achievements: [],
    study_sessions: [
      {
        id: 'sess-demo-01',
        subject_id: 'subj-pure-math',
        session_date: today,
        started_at: nowIso,
        ended_at: nowIso,
        duration_seconds: 5400,
        notes: 'Calculus revision',
      },
      {
        id: 'sess-demo-02',
        subject_id: 'subj-physics',
        session_date: today,
        started_at: nowIso,
        ended_at: nowIso,
        duration_seconds: 3600,
        notes: 'Mechanics MCQs',
      },
      {
        id: 'sess-demo-03',
        subject_id: 'subj-ict',
        session_date: today,
        started_at: nowIso,
        ended_at: nowIso,
        duration_seconds: 2700,
        notes: 'SQL practice',
      },
    ],
    task_templates: [
      {
        id: 'tpl-pure-past',
        subject_id: 'subj-pure-math',
        title: 'Pure Maths Past Paper Practice',
        description: 'Solve one structured question',
        priority: 'High',
        reminder_time: '',
      },
      {
        id: 'tpl-applied-drill',
        subject_id: 'subj-applied-math',
        title: 'Applied Maths Statics Drill',
        description: 'Complete 3 mechanics problems',
        priority: 'High',
        reminder_time: '',
      },
      {
        id: 'tpl-physics-mcq',
        subject_id: 'subj-physics',
        title: 'Physics MCQ Set (25 Questions)',
        description: 'Timed practice and mark corrections',
        priority: 'Medium',
        reminder_time: '',
      },
      {
        id: 'tpl-ict-sql',
        subject_id: 'subj-ict',
        title: 'ICT Database / Networking Revision',
        description: 'Practice SQL queries or ER diagram',
        priority: 'Medium',
        reminder_time: '',
      },
      {
        id: 'tpl-short-notes',
        subject_id: 'subj-physics',
        title: 'Short Notes & Formula Review',
        description: 'Quick evening memory recall',
        priority: 'Low',
        reminder_time: '',
      },
    ],
    settings: {
      exam_date: '2027-08-02',
      language: 'en',
      theme: 'light',
      last_csv_folder: '',
      notifications_enabled: true,
      minimize_to_tray: true,
      default_class_reminder_minutes: 15,
      google_auto_sync: true,
      default_reminder_minutes: 15,
      last_google_sync_at: '',
      daily_question_target: 15,
      daily_dist_pure: 3,
      daily_dist_applied: 3,
      daily_dist_physics: 5,
      daily_dist_ict: 4,
      weekly_question_goal: 90,
      personal_best_daily: 0,
      home_widgets: [...DEFAULT_HOME_WIDGETS],
    },
    sync_queue: [],
  };
}

const LEGACY_SUBJECT_COLORS: Record<string, string> = {
  'subj-pure-math': '#2563EB',
  'subj-applied-math': '#8B5CF6',
  'subj-physics': '#14B8A6',
  'subj-ict': '#F59E0B',
};

export function loadStore(): AppStoreState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return createInitialState();
    const parsed = JSON.parse(raw) as Partial<AppStoreState>;
    const base = createInitialState();
    const subjects = Array.isArray(parsed.subjects)
      ? parsed.subjects.map((s) =>
          s.id in LEGACY_SUBJECT_COLORS &&
          ['#2563EB', '#1D4ED8', '#3B82F6', ''].includes(s.color_hex)
            ? {...s, color_hex: LEGACY_SUBJECT_COLORS[s.id]}
            : s,
        )
      : base.subjects;
    return {
      subjects,
      tasks: Array.isArray(parsed.tasks) ? parsed.tasks : base.tasks,
      task_templates: Array.isArray(parsed.task_templates) ? parsed.task_templates : base.task_templates,
      classes: Array.isArray(parsed.classes) ? parsed.classes : base.classes,
      timetable: Array.isArray(parsed.timetable) ? parsed.timetable : base.timetable,
      calendar_events: Array.isArray(parsed.calendar_events) ? parsed.calendar_events : base.calendar_events,
      calendar_sync_queue: Array.isArray(parsed.calendar_sync_queue) ? parsed.calendar_sync_queue : [],
      papers: Array.isArray(parsed.papers) ? parsed.papers : base.papers,
      practice_questions: Array.isArray(parsed.practice_questions) ? parsed.practice_questions : [],
      daily_practice_items: Array.isArray(parsed.daily_practice_items) ? parsed.daily_practice_items : [],
      practice_history: Array.isArray(parsed.practice_history) ? parsed.practice_history : [],
      syllabus_ticks:
        parsed.syllabus_ticks && typeof parsed.syllabus_ticks === 'object' && !Array.isArray(parsed.syllabus_ticks)
          ? parsed.syllabus_ticks
          : {},
      achievements: Array.isArray(parsed.achievements) ? parsed.achievements : [],
      study_sessions: Array.isArray(parsed.study_sessions) ? parsed.study_sessions : base.study_sessions,
      settings: parsed.settings
        ? {
            ...base.settings,
            ...parsed.settings,
            home_widgets: Array.isArray(parsed.settings.home_widgets)
              ? parsed.settings.home_widgets
              : base.settings.home_widgets,
          }
        : base.settings,
      sync_queue: Array.isArray(parsed.sync_queue) ? parsed.sync_queue : [],
    };
  } catch {
    return createInitialState();
  }
}

export function saveStore(state: AppStoreState): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors in restricted iframe environments
  }
}
