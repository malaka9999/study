import {useRef, useState, type ChangeEvent, type FormEvent} from 'react';
import {
  Bell,
  CalendarCheck,
  ChevronDown,
  ChevronUp,
  Download,
  LogOut,
  Moon,
  RefreshCw,
  Smartphone,
  Sun,
  Trash2,
  Upload,
} from 'lucide-react';
import {createInitialState, makeId, todayIso} from '../storage';
import {REMINDER_OPTIONS, type AppStoreState, type AppTheme, type Language} from '../types';
import {getSubjectVisual} from '../utils/gamification';
import {ConfirmModal} from './ConfirmModal';
import {GoogleSignInButton} from './GoogleSignInButton';

interface SettingsViewProps {
  state: AppStoreState;
  onUpdateState: (updater: (prev: AppStoreState) => AppStoreState) => void;
  googleConnected: boolean;
  googleConnecting: boolean;
  googleSyncing: boolean;
  googleUserEmail: string | null;
  googleUserName: string | null;
  googleNeedsReconnect: boolean;
  googleError: string | null;
  onConnectGoogle: () => void;
  onDisconnectGoogle: () => void;
  onSyncNow: () => void;
}

export function SettingsView({
  state,
  onUpdateState,
  googleConnected,
  googleConnecting,
  googleSyncing,
  googleUserEmail,
  googleUserName,
  googleNeedsReconnect,
  googleError,
  onConnectGoogle,
  onDisconnectGoogle,
  onSyncNow,
}: SettingsViewProps) {
  const [newSubjectName, setNewSubjectName] = useState('');
  const [newSubjectGroup, setNewSubjectGroup] = useState('');
  const [notice, setNotice] = useState('');
  const [showSetupGuide, setShowSetupGuide] = useState(false);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleAddSubject = (e: FormEvent) => {
    e.preventDefault();
    if (!newSubjectName.trim()) return;
    const subj = {
      id: makeId('subj'),
      name: newSubjectName.trim(),
      parent_group: newSubjectGroup.trim(),
      color_hex: '#2563EB',
      sort_order: state.subjects.length + 1,
    };
    onUpdateState((prev) => ({...prev, subjects: [...prev.subjects, subj]}));
    setNewSubjectName('');
    setNewSubjectGroup('');
    setNotice('Subject added.');
  };

  const handleExportBackup = () => {
    const blob = new Blob([JSON.stringify(state, null, 2)], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `al_study_manager_backup_${todayIso()}.json`;
    a.click();
    URL.revokeObjectURL(url);
    setNotice('Backup JSON exported.');
  };

  const handleRestoreFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as Partial<AppStoreState>;
      const base = createInitialState();
      onUpdateState(() => ({
        subjects: Array.isArray(parsed.subjects) ? parsed.subjects : base.subjects,
        tasks: Array.isArray(parsed.tasks) ? parsed.tasks : base.tasks,
        task_templates: Array.isArray(parsed.task_templates) ? parsed.task_templates : base.task_templates,
        classes: Array.isArray(parsed.classes) ? parsed.classes : base.classes,
        timetable: Array.isArray(parsed.timetable) ? parsed.timetable : base.timetable,
        calendar_events: Array.isArray(parsed.calendar_events) ? parsed.calendar_events : base.calendar_events,
        calendar_sync_queue: Array.isArray(parsed.calendar_sync_queue) ? parsed.calendar_sync_queue : [],
        papers: Array.isArray(parsed.papers) ? parsed.papers : base.papers,
        practice_questions: Array.isArray(parsed.practice_questions)
          ? parsed.practice_questions
          : base.practice_questions,
        daily_practice_items: Array.isArray(parsed.daily_practice_items)
          ? parsed.daily_practice_items
          : base.daily_practice_items,
        practice_history: Array.isArray(parsed.practice_history)
          ? parsed.practice_history
          : base.practice_history,
        syllabus_ticks:
          parsed.syllabus_ticks && typeof parsed.syllabus_ticks === 'object' && !Array.isArray(parsed.syllabus_ticks)
            ? parsed.syllabus_ticks
            : base.syllabus_ticks,
        achievements: Array.isArray(parsed.achievements) ? parsed.achievements : base.achievements,
        study_sessions: Array.isArray(parsed.study_sessions) ? parsed.study_sessions : base.study_sessions,
        settings: parsed.settings ? {...base.settings, ...parsed.settings} : base.settings,
        sync_queue: Array.isArray(parsed.sync_queue) ? parsed.sync_queue : [],
      }));
      setNotice('Backup restored successfully.');
    } catch {
      setNotice('Invalid backup JSON file.');
    } finally {
      e.target.value = '';
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">Settings</h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Google Calendar sync, phone reminders, exam date, language (English / සිංහල), and backups.
        </p>
      </div>

      {notice && (
        <div className="rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] px-4 py-2.5 text-sm font-medium text-[#1E293B]">
          {notice}
        </div>
      )}

      {/* GOOGLE CALENDAR CONNECTION CARD */}
      <section className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-6 card-shadow">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#EFF6FF] text-[#2563EB]">
              <CalendarCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-[#1E293B]">Google Calendar Integration</h2>
              <p className="mt-0.5 text-sm text-[#64748B]">
                {googleConnected
                  ? `Connected as ${googleUserName ? `${googleUserName} (${googleUserEmail})` : googleUserEmail ?? 'Google Account'}`
                  : googleNeedsReconnect
                    ? 'Authorization expired or reload cleared the session token. Reconnect to resume live syncing.'
                    : 'Connect your personal Google Account to sync classes, study blocks, and receive phone reminders.'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`rounded-lg border px-2.5 py-1 text-xs font-semibold ${
                googleConnected
                  ? 'border-[#2563EB] bg-[#EFF6FF] text-[#2563EB]'
                  : 'border-[#DBEAFE] bg-[#F5F8FF] text-[#64748B]'
              }`}
            >
              {googleConnected ? 'Connected' : googleNeedsReconnect ? 'Reconnect Needed' : 'Not Connected'}
            </span>
          </div>
        </div>

        {googleError && (
          <div className="mt-4 rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-4 py-2.5 text-xs font-medium text-[#1E293B]">
            {googleError}
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-3">
          {!googleConnected ? (
            <GoogleSignInButton
              label={googleNeedsReconnect ? 'Reconnect Google Calendar' : 'Connect Google Calendar'}
              loading={googleConnecting}
              onClick={onConnectGoogle}
            />
          ) : (
            <>
              <button
                type="button"
                onClick={onSyncNow}
                disabled={googleSyncing}
                className="inline-flex items-center gap-2 rounded-xl bg-[#2563EB] px-4 py-2.5 text-sm font-semibold text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8] disabled:opacity-60"
              >
                <RefreshCw className={`h-4 w-4 ${googleSyncing ? 'animate-spin' : ''}`} />
                {googleSyncing ? 'Syncing...' : 'Sync Pending & Refresh'}
              </button>
              <button
                type="button"
                onClick={() => setConfirmDisconnect(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-4 py-2.5 text-sm font-medium text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
              >
                <LogOut className="h-4 w-4" />
                Disconnect
              </button>
            </>
          )}
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 border-t border-[#EFF6FF] pt-5 md:grid-cols-2">
          <label className="flex items-start gap-2.5 text-sm text-[#1E293B]">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 accent-[#2563EB]"
              checked={state.settings.google_auto_sync}
              onChange={(e) =>
                onUpdateState((prev) => ({
                  ...prev,
                  settings: {...prev.settings, google_auto_sync: e.target.checked},
                }))
              }
            />
            <span>
              <span className="block font-semibold">Automatic Calendar Sync</span>
              <span className="block text-xs text-[#64748B]">
                Automatically sync new or edited classes and scheduled study events (queued safely when offline).
              </span>
            </span>
          </label>

          <div>
            <label htmlFor="default-reminder" className="block text-xs font-semibold text-[#64748B]">
              Default Reminder Time
            </label>
            <select
              id="default-reminder"
              value={state.settings.default_reminder_minutes}
              onChange={(e) =>
                onUpdateState((prev) => ({
                  ...prev,
                  settings: {...prev.settings, default_reminder_minutes: Number(e.target.value)},
                }))
              }
              className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            >
              {REMINDER_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <p className="mt-1.5 text-[11px] text-[#64748B]">
              Queued offline changes: {state.calendar_sync_queue.length}
              {state.settings.last_google_sync_at
                ? ` · Last sync: ${new Date(state.settings.last_google_sync_at).toLocaleString()}`
                : ''}
            </p>
          </div>
        </div>

        {/* Phone Notifications Explanation */}
        <div className="mt-5 flex items-start gap-3 rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] p-4">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#EFF6FF] text-[#2563EB]">
            <Smartphone className="h-4 w-4" />
          </div>
          <div className="text-xs leading-relaxed text-[#64748B]">
            <p className="font-semibold text-[#1E293B]">How Phone Notifications Work</p>
            <p className="mt-0.5">
              Reminders (5, 10, 15, 30, or 60 minutes before each class or study session) are saved directly onto your
              Google Calendar events. To receive notifications on your phone, install the official{' '}
              <strong className="text-[#1E293B]">Google Calendar mobile app</strong>, sign in with the same connected
              Google account, and make sure app notifications are enabled in your phone settings.
            </p>
          </div>
        </div>

        {/* Collapsible Google Cloud Console Setup Instructions */}
        <div className="mt-4">
          <button
            type="button"
            onClick={() => setShowSetupGuide((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] hover:underline"
          >
            <Bell className="h-3.5 w-3.5" />
            <span>Google Cloud Console Setup Instructions</span>
            {showSetupGuide ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
          {showSetupGuide && (
            <ol className="mt-3 list-decimal space-y-1.5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 pl-8 text-xs leading-relaxed text-[#64748B]">
              <li>
                Open Google Cloud Console and confirm project <strong className="text-[#1E293B]">gen-lang-client-0638838649</strong> is selected.
              </li>
              <li>
                Go to <em>APIs &amp; Services → Library</em>, search for <strong className="text-[#1E293B]">Google Calendar API</strong>, and ensure it is enabled.
              </li>
              <li>
                Under <em>Google Auth Platform / OAuth consent screen</em>, add your Google account email as a Test User if the app is in Testing mode.
              </li>
              <li>
                If deploying to a custom domain later, add that domain to Firebase Authentication → <em>Authorized domains</em>.
              </li>
              <li>
                Return here and click <strong className="text-[#1E293B]">Connect Google Calendar</strong> — tokens stay securely in memory only and are never saved to browser storage.
              </li>
            </ol>
          )}
        </div>
      </section>

      {/* PREFERENCES & SUBJECTS */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-4 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-6 card-shadow">
          <h2 className="text-sm font-bold text-[#1E293B]">General Preferences & Backups</h2>
          <div>
            <label htmlFor="set-exam-date" className="block text-xs font-semibold text-[#64748B]">
              A/L Examination Date
            </label>
            <input
              id="set-exam-date"
              type="date"
              value={state.settings.exam_date}
              onChange={(e) => {
                const value = e.target.value;
                onUpdateState((prev) => ({...prev, settings: {...prev.settings, exam_date: value}}));
              }}
              className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="set-lang" className="block text-xs font-semibold text-[#64748B]">
              Language (භාෂාව)
            </label>
            <select
              id="set-lang"
              value={state.settings.language}
              onChange={(e) => {
                const lang = e.target.value as Language;
                onUpdateState((prev) => ({...prev, settings: {...prev.settings, language: lang}}));
              }}
              className="mt-1 w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            >
              <option value="en">English</option>
              <option value="si">සිංහල (Sinhala)</option>
            </select>
          </div>
          <div>
            <span className="block text-xs font-semibold text-[#64748B]">Appearance Theme</span>
            <div className="mt-1.5 grid grid-cols-2 gap-2">
              {([
                {value: 'light', label: 'Light Theme', icon: Sun},
                {value: 'dark', label: 'Dark Theme', icon: Moon},
              ] as Array<{value: AppTheme; label: string; icon: typeof Sun}>).map((opt) => {
                const Icon = opt.icon;
                const active = state.settings.theme === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() =>
                      onUpdateState((prev) => ({
                        ...prev,
                        settings: {...prev.settings, theme: opt.value},
                      }))
                    }
                    className={`flex items-center justify-center gap-2 rounded-xl border px-3 py-2 text-sm font-semibold transition-colors ${
                      active
                        ? 'border-[#2563EB] bg-[#2563EB] text-[#FFFFFF]'
                        : 'border-[#DBEAFE] bg-[#F5F8FF] text-[#1E293B] hover:border-[#2563EB] hover:bg-[#EFF6FF]'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm text-[#1E293B]">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[#2563EB]"
              checked={state.settings.notifications_enabled}
              onChange={(e) =>
                onUpdateState((prev) => ({
                  ...prev,
                  settings: {...prev.settings, notifications_enabled: e.target.checked},
                }))
              }
            />
            Enable local Windows desktop notifications
          </label>
          <label className="flex items-center gap-2 text-sm text-[#1E293B]">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[#2563EB]"
              checked={state.settings.minimize_to_tray}
              onChange={(e) =>
                onUpdateState((prev) => ({
                  ...prev,
                  settings: {...prev.settings, minimize_to_tray: e.target.checked},
                }))
              }
            />
            Keep running in Windows system tray when minimized
          </label>

          <div className="flex flex-wrap gap-2.5 border-t border-[#EFF6FF] pt-4">
            <button
              type="button"
              onClick={handleExportBackup}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
            >
              <Download className="h-4 w-4" />
              Export Backup
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept="application/json"
              className="hidden"
              onChange={handleRestoreFile}
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-4 py-2 text-sm font-medium text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              <Upload className="h-4 w-4 text-[#2563EB]" />
              Restore Backup
            </button>
          </div>
        </section>

        <section className="space-y-4 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-6 card-shadow">
          <h2 className="text-sm font-bold text-[#1E293B]">Subject Management</h2>
          <ul className="divide-y divide-[#EFF6FF] rounded-xl border border-[#DBEAFE]">
            {state.subjects.map((subj) => {
              const vis = getSubjectVisual(subj.id, subj.name, state.settings.theme === 'dark');
              return (
                <li key={subj.id} className="flex items-center justify-between px-3.5 py-2.5 text-sm">
                  <div className="flex items-center gap-2.5">
                    <span
                      className="h-3.5 w-3.5 shrink-0 rounded-full border border-white/20"
                      style={{backgroundColor: vis.color}}
                    />
                    <span className="font-semibold text-[#1E293B]">{subj.name}</span>
                    {subj.parent_group && (
                      <span className="text-xs text-[#64748B]">· {subj.parent_group}</span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      onUpdateState((prev) => ({
                        ...prev,
                        subjects: prev.subjects.filter((s) => s.id !== subj.id),
                      }))
                    }
                    className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                    aria-label={`Remove ${subj.name}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </li>
              );
            })}
          </ul>
          <form onSubmit={handleAddSubject} className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <input
              required
              placeholder="Subject name"
              value={newSubjectName}
              onChange={(e) => setNewSubjectName(e.target.value)}
              className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
            <input
              placeholder="Group (optional)"
              value={newSubjectGroup}
              onChange={(e) => setNewSubjectGroup(e.target.value)}
              className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-xl bg-[#2563EB] px-3 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
            >
              Add Subject
            </button>
          </form>
        </section>
      </div>

      <ConfirmModal
        open={confirmDisconnect}
        title="Disconnect Google Calendar?"
        description="Your local study records, tasks, and calendar events will remain safely stored in A/L Study Manager. Live syncing with Google Calendar will pause until you reconnect."
        confirmLabel="Disconnect"
        cancelLabel="Cancel"
        onCancel={() => setConfirmDisconnect(false)}
        onConfirm={() => {
          setConfirmDisconnect(false);
          onDisconnectGoogle();
        }}
      />
    </div>
  );
}
