export type Language = 'en' | 'si';
export type AppTheme = 'light' | 'dark';

export type NavKey =
  | 'dashboard'
  | 'daily_practice'
  | 'calendar'
  | 'tasks'
  | 'tracker'
  | 'papers'
  | 'settings'
  | 'classes'
  | 'csv'
  | 'source';

export type TaskPriority = 'Low' | 'Medium' | 'High';
export type PaperCategory = 'past' | 'teacher';
export type PaperStatus = 'Not Started' | 'In Progress' | 'Completed';
export type QuestionType = 'short' | 'mcq' | 'structured';
export type CalendarEventType = 'class' | 'study' | 'revision' | 'other';
export type CalendarSyncStatus = 'local' | 'synced' | 'pending' | 'error';
export type CalendarViewMode = 'day' | 'week' | 'month';

export const PAST_PAPER_YEARS: number[] = Array.from({length: 17}, (_, i) => 2010 + i);

export const DAYS_OF_WEEK = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
] as const;

export const REMINDER_OPTIONS = [
  {value: 0, label: 'None'},
  {value: 5, label: '5 minutes before'},
  {value: 10, label: '10 minutes before'},
  {value: 15, label: '15 minutes before'},
  {value: 30, label: '30 minutes before'},
  {value: 60, label: '1 hour before'},
] as const;

export interface Subject {
  id: string;
  name: string;
  parent_group: string;
  color_hex: string;
  sort_order: number;
}

export interface TaskItem {
  id: string;
  subject_id: string;
  title: string;
  description: string;
  task_date: string;
  priority: TaskPriority;
  is_completed: boolean;
  reminder_time: string;
  created_at: string;
  updated_at: string;
  google_event_id?: string | null;
}

export interface OnlineClass {
  id: string;
  class_name: string;
  subject_id: string;
  teacher_name: string;
  day_of_week: string;
  start_time: string;
  end_time: string;
  meeting_url: string;
  reminder_minutes: number;
  google_event_id?: string | null;
}

export interface TimetableSlot {
  id: string;
  day_of_week: string;
  start_time: string;
  end_time: string;
  subject_id: string;
  title: string;
  notes: string;
}

export interface CalendarEvent {
  id: string;
  title: string;
  event_type: CalendarEventType;
  subject_id: string;
  date: string; // YYYY-MM-DD
  start_time: string; // HH:MM
  end_time: string; // HH:MM
  description: string;
  meeting_url: string;
  reminder_minutes: number | null;
  google_event_id: string | null;
  sync_status: CalendarSyncStatus;
  source_kind: 'manual' | 'class' | 'task' | 'session' | 'google';
  source_id: string | null;
  updated_at: string;
}

export interface CalendarSyncQueueEntry {
  id: string;
  local_event_id: string;
  google_event_id: string | null;
  operation: 'upsert' | 'delete';
  summary?: string;
  created_at: string;
  last_error?: string;
}

export interface PaperItem {
  id: string;
  category: PaperCategory;
  subject_id: string;
  paper_name: string;
  year: number | null;
  paper_number: string;
  teacher_name: string;
  date_received: string;
  pdf_name: string;
  status: PaperStatus;
  marks_obtained: number | null;
  notes: string;
}

export interface PracticeQuestion {
  id: string;
  subject_id: string;
  year: number;
  question_type: QuestionType;
  question_number: number;
  title: string;
  question_text: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  correct_answer: string;
  explanation: string;
  selected_answer: string;
  pdf_name: string;
  image_name: string;
  is_completed: boolean;
  completed_at: string | null;
  notes: string;
}

export interface DailyPracticeItem {
  id: string;
  practice_date: string;
  question_id: string;
  subject_id: string;
  sort_order: number;
  is_completed: boolean;
  completed_at: string | null;
}

export interface PracticeHistoryEntry {
  id: string;
  question_id: string;
  subject_id: string;
  year: number;
  question_type: QuestionType;
  event_date: string;
  completed_at: string;
}

export interface AchievementUnlock {
  id: string;
  unlocked_at: string;
}

export interface StudySession {
  id: string;
  subject_id: string;
  session_date: string;
  started_at: string;
  ended_at: string;
  duration_seconds: number;
  notes: string;
}

export interface TaskTemplate {
  id: string;
  subject_id: string;
  title: string;
  description: string;
  priority: TaskPriority;
  reminder_time: string;
}

export interface AppSettings {
  exam_date: string;
  language: Language;
  theme: AppTheme;
  last_csv_folder: string;
  notifications_enabled: boolean;
  minimize_to_tray: boolean;
  default_class_reminder_minutes: number;
  google_auto_sync: boolean;
  default_reminder_minutes: number;
  last_google_sync_at: string;
  daily_question_target: number;
  daily_dist_pure: number;
  daily_dist_applied: number;
  daily_dist_physics: number;
  daily_dist_ict: number;
  weekly_question_goal: number;
  personal_best_daily: number;
}

export interface SyncQueueEntry {
  id: string;
  entity_type: string;
  entity_id: string;
  operation: 'upsert' | 'delete';
  created_at: string;
}

export interface AppStoreState {
  subjects: Subject[];
  tasks: TaskItem[];
  task_templates: TaskTemplate[];
  classes: OnlineClass[];
  timetable: TimetableSlot[];
  calendar_events: CalendarEvent[];
  calendar_sync_queue: CalendarSyncQueueEntry[];
  papers: PaperItem[];
  practice_questions: PracticeQuestion[];
  daily_practice_items: DailyPracticeItem[];
  practice_history: PracticeHistoryEntry[];
  achievements: AchievementUnlock[];
  study_sessions: StudySession[];
  settings: AppSettings;
  sync_queue: SyncQueueEntry[];
}
