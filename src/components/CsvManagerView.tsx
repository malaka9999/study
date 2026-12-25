import {useState, type ChangeEvent} from 'react';
import {Download, Upload} from 'lucide-react';
import {
  CSV_SCHEMAS,
  buildCsvWithBom,
  downloadCsvFile,
  validateCsvPreview,
  type CsvImportPreview,
  type ExportEntityType,
  type ImportEntityType,
} from '../csvUtils';
import {makeId, todayIso} from '../storage';
import type {AppStoreState, PaperStatus, TaskPriority} from '../types';

interface CsvManagerViewProps {
  state: AppStoreState;
  initialImportType?: ImportEntityType;
  onApplyState: (updater: (prev: AppStoreState) => AppStoreState) => void;
}

const IMPORT_OPTIONS: ImportEntityType[] = [
  'daily_tasks',
  'online_classes',
  'past_papers',
  'teacher_papers',
  'study_timetable',
];

const EXPORT_OPTIONS: {value: ExportEntityType; label: string}[] = [
  {value: 'daily_tasks', label: 'Daily Tasks'},
  {value: 'online_classes', label: 'Online Classes'},
  {value: 'past_papers', label: 'Past Papers'},
  {value: 'teacher_papers', label: 'Teacher Papers'},
  {value: 'study_sessions', label: 'Study Sessions'},
  {value: 'weekly_study_hours', label: 'Weekly Study Hours'},
  {value: 'all_records', label: 'All Application Records'},
];

export function CsvManagerView({state, initialImportType, onApplyState}: CsvManagerViewProps) {
  const [tab, setTab] = useState<'import' | 'export'>('import');
  const [importType, setImportType] = useState<ImportEntityType>(initialImportType || 'daily_tasks');
  const [importMode, setImportMode] = useState<'update' | 'add_only'>('update');
  const [preview, setPreview] = useState<CsvImportPreview | null>(null);
  const [feedback, setFeedback] = useState('');

  const [exportType, setExportType] = useState<ExportEntityType>('daily_tasks');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const subjectName = (subjectId: string) =>
    state.subjects.find((s) => s.id === subjectId)?.name ?? 'General';

  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setFeedback('');
    const text = await file.text();
    const result = validateCsvPreview(importType, text, state);
    setPreview(result);
    onApplyState((prev) => ({
      ...prev,
      settings: {...prev.settings, last_csv_folder: file.name},
    }));
    e.target.value = '';
  };

  const handleConfirmImport = () => {
    if (!preview || preview.missingColumns.length > 0) return;

    let inserted = 0;
    let updated = 0;
    let skippedDuplicates = 0;
    let skippedErrors = 0;

    onApplyState((prev) => {
      const next = structuredClone(prev);
      const resolveSubjectId = (name: string): string => {
        const clean = name.trim();
        if (!clean) return next.subjects[0]?.id ?? '';
        const found = next.subjects.find(
          (s) => s.name.toLowerCase() === clean.toLowerCase() || s.id === clean,
        );
        if (found) return found.id;
        const created = {
          id: makeId('subj'),
          name: clean,
          parent_group: '',
          color_hex: '#2563EB',
          sort_order: next.subjects.length + 1,
        };
        next.subjects.push(created);
        return created.id;
      };

      const nowIso = new Date().toISOString();
      for (const prow of preview.rows) {
        if (prow.action === 'error') {
          skippedErrors++;
          continue;
        }
        if (prow.action === 'update' && importMode === 'add_only') {
          skippedDuplicates++;
          continue;
        }
        const d = prow.data;
        const subjectId = resolveSubjectId(d.subject || '');

        if (preview.entityType === 'daily_tasks') {
          const id = d.id || makeId('task');
          const idx = next.tasks.findIndex((t) => t.id === id);
          const priority = (['Low', 'Medium', 'High'].includes(d.priority) ? d.priority : 'Medium') as TaskPriority;
          const record = {
            id,
            subject_id: subjectId,
            title: d.title,
            description: d.description || '',
            task_date: d.task_date || todayIso(),
            priority,
            is_completed: ['1', 'true', 'yes', 'completed'].includes((d.is_completed || '').toLowerCase()),
            reminder_time: d.reminder_time || '',
            created_at: idx >= 0 ? next.tasks[idx].created_at : nowIso,
            updated_at: nowIso,
          };
          if (idx >= 0) next.tasks[idx] = record;
          else next.tasks.push(record);
        } else if (preview.entityType === 'online_classes') {
          const id = d.id || makeId('cls');
          const idx = next.classes.findIndex((c) => c.id === id);
          const record = {
            id,
            class_name: d.class_name,
            subject_id: subjectId,
            teacher_name: d.teacher_name || '',
            day_of_week: d.day_of_week || 'Monday',
            start_time: d.start_time || '08:00',
            end_time: d.end_time || '10:00',
            meeting_url: d.meeting_url || '',
            reminder_minutes: Number(d.reminder_minutes) || 15,
          };
          if (idx >= 0) next.classes[idx] = record;
          else next.classes.push(record);
        } else if (preview.entityType === 'past_papers' || preview.entityType === 'teacher_papers') {
          const id = d.id || makeId('pap');
          const idx = next.papers.findIndex((p) => p.id === id);
          const status = (
            ['Not Started', 'In Progress', 'Completed'].includes(d.status) ? d.status : 'Not Started'
          ) as PaperStatus;
          const record = {
            id,
            category: preview.entityType === 'past_papers' ? ('past' as const) : ('teacher' as const),
            subject_id: subjectId,
            paper_name: d.paper_name,
            year: d.year ? Number(d.year) : null,
            paper_number: d.paper_number || '',
            teacher_name: d.teacher_name || '',
            date_received: d.date_received || '',
            pdf_name: d.pdf_path || '',
            status,
            marks_obtained: d.marks_obtained !== '' && d.marks_obtained != null ? Number(d.marks_obtained) : null,
            notes: d.notes || '',
          };
          if (idx >= 0) next.papers[idx] = record;
          else next.papers.push(record);
        } else if (preview.entityType === 'study_timetable') {
          const id = d.id || makeId('tt');
          const idx = next.timetable.findIndex((tt) => tt.id === id);
          const record = {
            id,
            day_of_week: d.day_of_week || 'Monday',
            start_time: d.start_time || '06:00',
            end_time: d.end_time || '08:00',
            subject_id: subjectId,
            title: d.title,
            notes: d.notes || '',
          };
          if (idx >= 0) next.timetable[idx] = record;
          else next.timetable.push(record);
        }

        next.sync_queue.push({
          id: makeId('sync'),
          entity_type: preview.entityType,
          entity_id: d.id || 'new',
          operation: 'upsert',
          created_at: nowIso,
        });

        if (prow.action === 'update') updated++;
        else inserted++;
      }
      return next;
    });

    setFeedback(
      `Import complete — Inserted: ${inserted} · Updated: ${updated} · Skipped duplicates: ${skippedDuplicates} · Skipped errors: ${skippedErrors}.`,
    );
    setPreview(null);
  };

  const handleExport = () => {
    let columns: string[] = [];
    let rows: Record<string, unknown>[] = [];

    if (exportType === 'daily_tasks') {
      columns = CSV_SCHEMAS.daily_tasks.columns;
      rows = state.tasks
        .filter((t) => (!startDate || t.task_date >= startDate) && (!endDate || t.task_date <= endDate))
        .map((t) => ({
          id: t.id,
          title: t.title,
          subject: subjectName(t.subject_id),
          task_date: t.task_date,
          priority: t.priority,
          is_completed: t.is_completed ? 1 : 0,
          description: t.description,
          reminder_time: t.reminder_time,
        }));
    } else if (exportType === 'online_classes') {
      columns = CSV_SCHEMAS.online_classes.columns;
      rows = state.classes.map((c) => ({
        id: c.id,
        class_name: c.class_name,
        subject: subjectName(c.subject_id),
        teacher_name: c.teacher_name,
        day_of_week: c.day_of_week,
        start_time: c.start_time,
        end_time: c.end_time,
        meeting_url: c.meeting_url,
        reminder_minutes: c.reminder_minutes,
      }));
    } else if (exportType === 'past_papers') {
      columns = CSV_SCHEMAS.past_papers.columns;
      rows = state.papers
        .filter((p) => p.category === 'past')
        .map((p) => ({
          id: p.id,
          subject: subjectName(p.subject_id),
          year: p.year ?? '',
          paper_name: p.paper_name,
          paper_number: p.paper_number,
          pdf_path: p.pdf_name,
          status: p.status,
          marks_obtained: p.marks_obtained ?? '',
          notes: p.notes,
        }));
    } else if (exportType === 'teacher_papers') {
      columns = CSV_SCHEMAS.teacher_papers.columns;
      rows = state.papers
        .filter((p) => p.category === 'teacher')
        .filter((p) => (!startDate || !p.date_received || p.date_received >= startDate) && (!endDate || !p.date_received || p.date_received <= endDate))
        .map((p) => ({
          id: p.id,
          subject: subjectName(p.subject_id),
          teacher_name: p.teacher_name,
          paper_name: p.paper_name,
          date_received: p.date_received,
          pdf_path: p.pdf_name,
          status: p.status,
          marks_obtained: p.marks_obtained ?? '',
          notes: p.notes,
        }));
    } else if (exportType === 'study_sessions') {
      columns = ['id', 'session_date', 'subject', 'started_at', 'ended_at', 'duration_seconds', 'duration_hours', 'notes'];
      rows = state.study_sessions
        .filter((s) => (!startDate || s.session_date >= startDate) && (!endDate || s.session_date <= endDate))
        .map((s) => ({
          id: s.id,
          session_date: s.session_date,
          subject: subjectName(s.subject_id),
          started_at: s.started_at,
          ended_at: s.ended_at,
          duration_seconds: s.duration_seconds,
          duration_hours: (s.duration_seconds / 3600).toFixed(2),
          notes: s.notes,
        }));
    } else if (exportType === 'weekly_study_hours') {
      columns = ['subject', 'seconds', 'hours'];
      const totals: Record<string, number> = {};
      state.study_sessions.forEach((s) => {
        const name = subjectName(s.subject_id);
        totals[name] = (totals[name] || 0) + s.duration_seconds;
      });
      let all = 0;
      rows = Object.entries(totals).map(([subject, seconds]) => {
        all += seconds;
        return {subject, seconds, hours: (seconds / 3600).toFixed(2)};
      });
      rows.push({subject: 'TOTAL', seconds: all, hours: (all / 3600).toFixed(2)});
    } else {
      columns = ['record_type', 'id', 'title_or_name', 'subject', 'date_or_day', 'status_or_priority', 'extra'];
      rows = [
        ...state.tasks.map((t) => ({
          record_type: 'task',
          id: t.id,
          title_or_name: t.title,
          subject: subjectName(t.subject_id),
          date_or_day: t.task_date,
          status_or_priority: `${t.priority} / ${t.is_completed ? 'Done' : 'Open'}`,
          extra: t.description,
        })),
        ...state.classes.map((c) => ({
          record_type: 'class',
          id: c.id,
          title_or_name: c.class_name,
          subject: subjectName(c.subject_id),
          date_or_day: `${c.day_of_week} ${c.start_time}-${c.end_time}`,
          status_or_priority: c.teacher_name,
          extra: c.meeting_url,
        })),
        ...state.papers.map((p) => ({
          record_type: `${p.category}_paper`,
          id: p.id,
          title_or_name: p.paper_name,
          subject: subjectName(p.subject_id),
          date_or_day: p.year ?? p.date_received,
          status_or_priority: p.status,
          extra: p.notes,
        })),
      ];
    }

    const csv = buildCsvWithBom(columns, rows);
    downloadCsvFile(`${exportType}.csv`, csv);
    setFeedback(`Exported ${rows.length} row(s) with UTF-8 BOM to ${exportType}.csv.`);
  };

  const validCount = preview?.rows.filter((r) => r.action === 'new' || r.action === 'update').length ?? 0;
  const dupCount = preview?.rows.filter((r) => r.action === 'update').length ?? 0;
  const errCount = preview?.rows.filter((r) => r.action === 'error').length ?? 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">CSV Data Management</h1>
        <p className="mt-1 text-sm text-[#64748B]">
          Bulk import and update records by unique ID using UTF-8 with BOM CSV files for Excel and Sinhala support.
        </p>
      </div>

      <div className="inline-flex rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] p-1">
        <button
          type="button"
          onClick={() => setTab('import')}
          className={`whitespace-nowrap rounded-md px-4 py-1.5 text-sm font-medium transition-colors ${
            tab === 'import'
              ? 'border border-[#DBEAFE] bg-[#FFFFFF] text-[#2563EB]'
              : 'border border-transparent text-[#64748B] hover:text-[#1E293B]'
          }`}
        >
          Import CSV
        </button>
        <button
          type="button"
          onClick={() => setTab('export')}
          className={`whitespace-nowrap rounded-md px-4 py-1.5 text-sm font-medium transition-colors ${
            tab === 'export'
              ? 'border border-[#DBEAFE] bg-[#FFFFFF] text-[#2563EB]'
              : 'border border-transparent text-[#64748B] hover:text-[#1E293B]'
          }`}
        >
          Export CSV
        </button>
      </div>

      {feedback && (
        <div className="rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] px-4 py-3 text-sm text-[#1E293B]">
          {feedback}
        </div>
      )}

      {tab === 'import' ? (
        <div className="space-y-4 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-6">
          <div className="flex flex-wrap items-center gap-3">
            <label htmlFor="csv-import-type" className="text-sm font-medium text-[#1E293B]">
              Dataset
            </label>
            <select
              id="csv-import-type"
              value={importType}
              onChange={(e) => {
                setImportType(e.target.value as ImportEntityType);
                setPreview(null);
              }}
              className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            >
              {IMPORT_OPTIONS.map((key) => (
                <option key={key} value={key}>
                  {CSV_SCHEMAS[key].label}
                </option>
              ))}
            </select>

            <label className="inline-flex cursor-pointer items-center gap-2 whitespace-nowrap rounded-lg bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8]">
              <Upload className="h-4 w-4" />
              Select CSV File
              <input type="file" accept=".csv,text/csv" onChange={handleFileChange} className="sr-only" />
            </label>

            <a
              href={`/api/templates/${importType}_template.csv`}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              <Download className="h-4 w-4 text-[#2563EB]" />
              Download Template
            </a>
          </div>

          <div className="flex flex-wrap items-center gap-6 rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] px-4 py-3 text-sm text-[#1E293B]">
            <label className="inline-flex items-center gap-2">
              <input
                type="radio"
                name="import-mode"
                className="accent-[#2563EB]"
                checked={importMode === 'add_only'}
                onChange={() => setImportMode('add_only')}
              />
              Add New Records Only
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="radio"
                name="import-mode"
                className="accent-[#2563EB]"
                checked={importMode === 'update'}
                onChange={() => setImportMode('update')}
              />
              Update Existing Records (match by unique ID)
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#64748B]">
            <span>
              Required columns: <span className="font-mono text-[#1E293B]">{CSV_SCHEMAS[importType].required.join(', ')}</span>
            </span>
            {state.settings.last_csv_folder && (
              <span>Last CSV: <span className="font-mono text-[#1E293B]">{state.settings.last_csv_folder}</span></span>
            )}
          </div>

          {preview ? (
            <div className="space-y-4">
              {preview.missingColumns.length > 0 ? (
                <div className="rounded-lg border border-[#2563EB] bg-[#EFF6FF] px-4 py-3 text-sm text-[#1E293B]">
                  Validation error — Missing required columns: {preview.missingColumns.join(', ')}
                </div>
              ) : (
                <p className="text-sm text-[#1E293B] tabular-nums">
                  {preview.rows.length} row(s) scanned · {validCount} valid · {dupCount} matching existing ID(s) · {errCount} error(s)
                </p>
              )}

              <div className="overflow-x-auto rounded-lg border border-[#DBEAFE]">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] text-xs font-semibold text-[#64748B]">
                    <tr>
                      <th className="px-3 py-2">Row</th>
                      <th className="px-3 py-2">Action</th>
                      <th className="px-3 py-2">Preview</th>
                      <th className="px-3 py-2">Validation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EFF6FF]">
                    {preview.rows.map((r) => (
                      <tr key={r.rowNumber}>
                        <td className="px-3 py-2 font-mono text-xs text-[#64748B] tabular-nums">{r.rowNumber}</td>
                        <td className="px-3 py-2 text-xs font-semibold text-[#1E293B]">{r.action}</td>
                        <td className="px-3 py-2 text-xs text-[#1E293B]">
                          {Object.entries(r.data)
                            .filter(([, v]) => v !== '')
                            .slice(0, 4)
                            .map(([k, v]) => `${k}=${v}`)
                            .join(' · ')}
                        </td>
                        <td className={`px-3 py-2 text-xs font-medium ${r.errors.length > 0 ? 'text-[#1E293B]' : 'text-[#2563EB]'}`}>
                          {r.errors.length > 0 ? `Error: ${r.errors.join('; ')}` : 'Valid'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setPreview(null)}
                  className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-4 py-2 text-sm font-medium text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#1E293B]"
                >
                  Clear Preview
                </button>
                <button
                  type="button"
                  onClick={handleConfirmImport}
                  disabled={preview.missingColumns.length > 0 || validCount === 0}
                  className="rounded-lg bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8] disabled:opacity-50"
                >
                  Confirm Import
                </button>
              </div>
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-[#DBEAFE] bg-[#F5F8FF] py-10 text-center text-sm text-[#64748B]">
              Select a CSV file to validate columns and preview bulk updates before saving.
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-6">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div>
              <label htmlFor="csv-export-type" className="block text-xs font-medium text-[#64748B]">
                Export Dataset
              </label>
              <select
                id="csv-export-type"
                value={exportType}
                onChange={(e) => setExportType(e.target.value as ExportEntityType)}
                className="mt-1.5 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
              >
                {EXPORT_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="csv-start-date" className="block text-xs font-medium text-[#64748B]">
                Start Date (optional)
              </label>
              <input
                id="csv-start-date"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="csv-end-date" className="block text-xs font-medium text-[#64748B]">
                End Date (optional)
              </label>
              <input
                id="csv-end-date"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
              />
            </div>
          </div>

          <button
            type="button"
            onClick={handleExport}
            className="inline-flex items-center gap-2 rounded-lg bg-[#2563EB] px-5 py-2 text-sm font-semibold text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8]"
          >
            <Download className="h-4 w-4" />
            Export CSV (UTF-8 BOM)
          </button>
        </div>
      )}
    </div>
  );
}
