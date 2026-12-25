import {DAYS_OF_WEEK, type AppStoreState} from './types';

export type ImportEntityType =
  | 'daily_tasks'
  | 'online_classes'
  | 'past_papers'
  | 'teacher_papers'
  | 'study_timetable';

export type ExportEntityType =
  | ImportEntityType
  | 'study_sessions'
  | 'weekly_study_hours'
  | 'all_records';

export interface CsvSchema {
  label: string;
  columns: string[];
  required: string[];
}

export const CSV_SCHEMAS: Record<ImportEntityType, CsvSchema> = {
  daily_tasks: {
    label: 'Daily Tasks',
    columns: ['id', 'title', 'subject', 'task_date', 'priority', 'is_completed', 'description', 'reminder_time'],
    required: ['title', 'task_date'],
  },
  online_classes: {
    label: 'Online Classes',
    columns: ['id', 'class_name', 'subject', 'teacher_name', 'day_of_week', 'start_time', 'end_time', 'meeting_url', 'reminder_minutes'],
    required: ['class_name', 'day_of_week', 'start_time', 'end_time'],
  },
  past_papers: {
    label: 'Past Papers',
    columns: ['id', 'subject', 'year', 'paper_name', 'paper_number', 'pdf_path', 'status', 'marks_obtained', 'notes'],
    required: ['paper_name', 'year'],
  },
  teacher_papers: {
    label: 'Teacher Papers',
    columns: ['id', 'subject', 'teacher_name', 'paper_name', 'date_received', 'pdf_path', 'status', 'marks_obtained', 'notes'],
    required: ['paper_name', 'teacher_name'],
  },
  study_timetable: {
    label: 'Study Timetable',
    columns: ['id', 'day_of_week', 'start_time', 'end_time', 'subject', 'title', 'notes'],
    required: ['day_of_week', 'start_time', 'end_time', 'title'],
  },
};

export function parseCsvText(rawText: string): {headers: string[]; rows: Record<string, string>[]} {
  const text = rawText.replace(/^\uFEFF/, '');
  const records: string[][] = [];
  let row: string[] = [];
  let field = '';
  let inQuotes = false;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    const next = text[i + 1];
    if (inQuotes) {
      if (ch === '"' && next === '"') {
        field += '"';
        i++;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      row.push(field.trim());
      field = '';
    } else if (ch === '\r' && next === '\n') {
      row.push(field.trim());
      records.push(row);
      row = [];
      field = '';
      i++;
    } else if (ch === '\n' || ch === '\r') {
      row.push(field.trim());
      records.push(row);
      row = [];
      field = '';
    } else {
      field += ch;
    }
  }
  if (field.length > 0 || row.length > 0) {
    row.push(field.trim());
    records.push(row);
  }

  const nonEmpty = records.filter((r) => r.some((cell) => cell !== ''));
  if (nonEmpty.length === 0) {
    return {headers: [], rows: []};
  }
  const headers = nonEmpty[0];
  const rows = nonEmpty.slice(1).map((cells) => {
    const obj: Record<string, string> = {};
    headers.forEach((h, idx) => {
      obj[h] = cells[idx] ?? '';
    });
    return obj;
  });
  return {headers, rows};
}

function escapeCsvCell(value: unknown): string {
  const str = String(value ?? '');
  if (str.includes('"') || str.includes(',') || str.includes('\n') || str.includes('\r')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function buildCsvWithBom(columns: string[], rows: Record<string, unknown>[]): string {
  const headerLine = columns.map(escapeCsvCell).join(',');
  const bodyLines = rows.map((row) => columns.map((c) => escapeCsvCell(row[c])).join(','));
  return '\uFEFF' + [headerLine, ...bodyLines].join('\r\n');
}

export function downloadCsvFile(filename: string, content: string): void {
  const blob = new Blob([content], {type: 'text/csv;charset=utf-8;'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export interface PreviewCsvRow {
  rowNumber: number;
  data: Record<string, string>;
  action: 'new' | 'update' | 'error';
  errors: string[];
}

export interface CsvImportPreview {
  entityType: ImportEntityType;
  missingColumns: string[];
  rows: PreviewCsvRow[];
}

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const TIME_RE = /^\d{2}:\d{2}$/;

export function validateCsvPreview(
  entityType: ImportEntityType,
  rawText: string,
  state: AppStoreState,
): CsvImportPreview {
  const schema = CSV_SCHEMAS[entityType];
  const {headers, rows} = parseCsvText(rawText);
  const missingColumns = schema.required.filter((col) => !headers.includes(col));

  const existingIds = new Set<string>();
  if (entityType === 'daily_tasks') state.tasks.forEach((t) => existingIds.add(t.id));
  if (entityType === 'online_classes') state.classes.forEach((c) => existingIds.add(c.id));
  if (entityType === 'past_papers' || entityType === 'teacher_papers') {
    state.papers.forEach((p) => existingIds.add(p.id));
  }
  if (entityType === 'study_timetable') state.timetable.forEach((tt) => existingIds.add(tt.id));

  const seenIds = new Set<string>();
  const previewRows: PreviewCsvRow[] = rows.map((data, idx) => {
    const errors: string[] = [];
    for (const req of schema.required) {
      if (!data[req]) errors.push(`Missing '${req}'`);
    }
    const id = data.id || '';
    if (id && seenIds.has(id)) {
      errors.push(`Duplicate ID '${id}' in file`);
    }
    if (id) seenIds.add(id);

    if (entityType === 'daily_tasks') {
      if (data.task_date && !ISO_DATE_RE.test(data.task_date)) errors.push('task_date must be YYYY-MM-DD');
      if (data.priority && !['Low', 'Medium', 'High'].includes(data.priority)) {
        errors.push('priority must be Low, Medium, or High');
      }
      if (data.reminder_time && !TIME_RE.test(data.reminder_time)) errors.push('reminder_time must be HH:MM');
    } else if (entityType === 'online_classes') {
      if (data.day_of_week && !DAYS_OF_WEEK.includes(data.day_of_week as (typeof DAYS_OF_WEEK)[number])) {
        errors.push('Invalid weekday name');
      }
      if (data.start_time && !TIME_RE.test(data.start_time)) errors.push('start_time must be HH:MM');
      if (data.end_time && !TIME_RE.test(data.end_time)) errors.push('end_time must be HH:MM');
    } else if (entityType === 'past_papers') {
      if (data.year && (Number.isNaN(Number(data.year)) || Number(data.year) < 1970 || Number(data.year) > 2100)) {
        errors.push('year must be 1970-2100');
      }
      if (data.status && !['Not Started', 'In Progress', 'Completed'].includes(data.status)) {
        errors.push('Invalid status');
      }
    } else if (entityType === 'teacher_papers') {
      if (data.date_received && !ISO_DATE_RE.test(data.date_received)) {
        errors.push('date_received must be YYYY-MM-DD');
      }
      if (data.status && !['Not Started', 'In Progress', 'Completed'].includes(data.status)) {
        errors.push('Invalid status');
      }
    } else if (entityType === 'study_timetable') {
      if (data.day_of_week && !DAYS_OF_WEEK.includes(data.day_of_week as (typeof DAYS_OF_WEEK)[number])) {
        errors.push('Invalid weekday name');
      }
      if (data.start_time && !TIME_RE.test(data.start_time)) errors.push('start_time must be HH:MM');
      if (data.end_time && !TIME_RE.test(data.end_time)) errors.push('end_time must be HH:MM');
    }

    if (errors.length > 0) {
      return {rowNumber: idx + 2, data, action: 'error', errors};
    }
    if (id && existingIds.has(id)) {
      return {rowNumber: idx + 2, data, action: 'update', errors: []};
    }
    return {rowNumber: idx + 2, data, action: 'new', errors: []};
  });

  return {entityType, missingColumns, rows: previewRows};
}
