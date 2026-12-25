import {useState, type ChangeEvent, type FormEvent} from 'react';
import {FolderSearch, Plus, Search, Trash2} from 'lucide-react';
import {scanPdfFileList, type ScannedPdfCandidate} from '../pdfScanner';
import {makeId, todayIso} from '../storage';
import type {AppStoreState, PaperCategory, PaperItem, PaperStatus} from '../types';

interface PapersViewProps {
  state: AppStoreState;
  onApplyState: (updater: (prev: AppStoreState) => AppStoreState) => void;
}

export function PapersView({state, onApplyState}: PapersViewProps) {
  const [category, setCategory] = useState<PaperCategory>('past');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'All' | PaperStatus>('All');
  const [showForm, setShowForm] = useState(false);

  const [scanMsg, setScanMsg] = useState('');
  const [ambiguousQueue, setAmbiguousQueue] = useState<
    Array<{item: ScannedPdfCandidate; subjectId: string; category: PaperCategory}>
  >([]);

  const [paperName, setPaperName] = useState('');
  const [subjectId, setSubjectId] = useState(state.subjects[0]?.id ?? '');
  const [year, setYear] = useState('2024');
  const [paperNumber, setPaperNumber] = useState('Paper I');
  const [teacherName, setTeacherName] = useState('');
  const [dateReceived, setDateReceived] = useState(todayIso());
  const [status, setStatus] = useState<PaperStatus>('Not Started');
  const [marks, setMarks] = useState('');
  const [pdfName, setPdfName] = useState('');
  const [notes, setNotes] = useState('');

  const subjectName = (id: string) => state.subjects.find((s) => s.id === id)?.name ?? 'General';

  const filtered = state.papers.filter((p) => {
    if (p.category !== category) return false;
    if (statusFilter !== 'All' && p.status !== statusFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      return (
        p.paper_name.toLowerCase().includes(q) ||
        p.teacher_name.toLowerCase().includes(q) ||
        p.notes.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const handleScanFolder = (e: ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    const candidates = scanPdfFileList(files, state.subjects);
    if (candidates.length === 0) {
      setScanMsg('No PDF files were found in the selected folder.');
      e.target.value = '';
      return;
    }

    const autoItems: PaperItem[] = [];
    const needReview: Array<{item: ScannedPdfCandidate; subjectId: string; category: PaperCategory}> = [];

    for (const c of candidates) {
      if (c.isAmbiguous) {
        needReview.push({
          item: c,
          subjectId: c.subjectId || state.subjects[0]?.id || '',
          category: c.category || 'past',
        });
      } else {
        autoItems.push({
          id: makeId('pap'),
          category: c.category || 'past',
          subject_id: c.subjectId || state.subjects[0]?.id || '',
          paper_name: c.paperName,
          year: c.year,
          paper_number: c.paperNumber,
          teacher_name: '',
          date_received: c.category === 'teacher' ? todayIso() : '',
          pdf_name: c.pdfName,
          status: 'Not Started',
          marks_obtained: null,
          notes: '',
        });
      }
    }

    if (autoItems.length > 0) {
      onApplyState((prev) => ({
        ...prev,
        papers: [...autoItems, ...prev.papers],
      }));
    }

    setAmbiguousQueue(needReview);
    setScanMsg(
      needReview.length > 0
        ? `Added ${autoItems.length} PDF(s) automatically. Please confirm ${needReview.length} ambiguous file(s) below.`
        : `Automatically added ${autoItems.length} PDF(s) to your library.`,
    );
    e.target.value = '';
  };

  const handleSaveAmbiguous = () => {
    const resolved: PaperItem[] = ambiguousQueue.map((entry) => ({
      id: makeId('pap'),
      category: entry.category,
      subject_id: entry.subjectId,
      paper_name: entry.item.paperName,
      year: entry.item.year,
      paper_number: entry.item.paperNumber,
      teacher_name: '',
      date_received: entry.category === 'teacher' ? todayIso() : '',
      pdf_name: entry.item.pdfName,
      status: 'Not Started',
      marks_obtained: null,
      notes: '',
    }));
    onApplyState((prev) => ({
      ...prev,
      papers: [...resolved, ...prev.papers],
    }));
    setScanMsg(`Added ${resolved.length} reviewed PDF(s) to your library.`);
    setAmbiguousQueue([]);
  };

  const handleAdd = (e: FormEvent) => {
    e.preventDefault();
    if (!paperName.trim()) return;
    const item: PaperItem = {
      id: makeId('pap'),
      category,
      subject_id: subjectId,
      paper_name: paperName.trim(),
      year: category === 'past' ? Number(year) || null : null,
      paper_number: category === 'past' ? paperNumber.trim() : '',
      teacher_name: category === 'teacher' ? teacherName.trim() : '',
      date_received: category === 'teacher' ? dateReceived : '',
      pdf_name: pdfName.trim(),
      status,
      marks_obtained: marks.trim() !== '' ? Number(marks) : null,
      notes: notes.trim(),
    };
    onApplyState((prev) => ({
      ...prev,
      papers: [item, ...prev.papers],
      sync_queue: [
        ...prev.sync_queue,
        {id: makeId('sync'), entity_type: 'papers', entity_id: item.id, operation: 'upsert', created_at: new Date().toISOString()},
      ],
    }));
    setPaperName('');
    setMarks('');
    setPdfName('');
    setNotes('');
    setShowForm(false);
  };

  const handleDelete = (id: string) => {
    onApplyState((prev) => ({
      ...prev,
      papers: prev.papers.filter((p) => p.id !== id),
      sync_queue: [
        ...prev.sync_queue,
        {id: makeId('sync'), entity_type: 'papers', entity_id: id, operation: 'delete', created_at: new Date().toISOString()},
      ],
    }));
  };

  const handleStatusChange = (id: string, nextStatus: PaperStatus) => {
    onApplyState((prev) => ({
      ...prev,
      papers: prev.papers.map((p) => (p.id === id ? {...p, status: nextStatus} : p)),
    }));
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">Papers Library</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Select a folder to auto-scan PDFs into Past Papers and Teacher Papers, or review only ambiguous files.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-2 whitespace-nowrap rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-4 py-2 text-sm font-medium text-[#1E293B] transition-colors hover:bg-[#EFF6FF] hover:text-[#2563EB]">
            <FolderSearch className="h-4 w-4 text-[#2563EB]" />
            Scan PDF Folder
            <input
              type="file"
              accept=".pdf"
              multiple
              webkitdirectory=""
              onChange={handleScanFolder}
              className="sr-only"
            />
          </label>
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            className="inline-flex items-center gap-2 whitespace-nowrap rounded-lg bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
          >
            <Plus className="h-4 w-4" />
            Add {category === 'past' ? 'Past Paper' : 'Teacher Paper'}
          </button>
        </div>
      </div>

      {scanMsg && (
        <div className="rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] px-4 py-3 text-sm text-[#1E293B]">
          {scanMsg}
        </div>
      )}

      {ambiguousQueue.length > 0 && (
        <div className="space-y-3 rounded-xl border border-[#2563EB] bg-[#FFFFFF] p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-[#1E293B]">
              Review Needed: Confirm {ambiguousQueue.length} Ambiguous File(s)
            </h2>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setAmbiguousQueue([])}
                className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#1E293B]"
              >
                Skip
              </button>
              <button
                type="button"
                onClick={handleSaveAmbiguous}
                className="rounded-lg bg-[#2563EB] px-3 py-1.5 text-xs font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
              >
                Add Reviewed Files
              </button>
            </div>
          </div>
          <div className="overflow-x-auto rounded-lg border border-[#DBEAFE]">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] text-xs font-semibold text-[#64748B]">
                <tr>
                  <th className="px-3 py-2">File</th>
                  <th className="px-3 py-2">Reason</th>
                  <th className="px-3 py-2">Subject</th>
                  <th className="px-3 py-2">Category</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFF6FF]">
                {ambiguousQueue.map((entry, idx) => (
                  <tr key={entry.item.id}>
                    <td className="px-3 py-2 font-mono text-xs text-[#1E293B]">{entry.item.relativePath}</td>
                    <td className="px-3 py-2 text-xs text-[#64748B]">{entry.item.reasons.join(', ')}</td>
                    <td className="px-3 py-2">
                      <select
                        value={entry.subjectId}
                        onChange={(e) => {
                          const val = e.target.value;
                          setAmbiguousQueue((prev) =>
                            prev.map((row, i) => (i === idx ? {...row, subjectId: val} : row)),
                          );
                        }}
                        className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2 py-1 text-xs text-[#1E293B]"
                      >
                        {state.subjects.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-3 py-2">
                      <select
                        value={entry.category}
                        onChange={(e) => {
                          const val = e.target.value as PaperCategory;
                          setAmbiguousQueue((prev) =>
                            prev.map((row, i) => (i === idx ? {...row, category: val} : row)),
                          );
                        }}
                        className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2 py-1 text-xs text-[#1E293B]"
                      >
                        <option value="past">Past Paper</option>
                        <option value="teacher">Teacher Paper</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] p-1">
          <button
            type="button"
            onClick={() => setCategory('past')}
            className={`whitespace-nowrap rounded-md px-4 py-1.5 text-sm font-medium ${
              category === 'past'
                ? 'border border-[#DBEAFE] bg-[#FFFFFF] text-[#2563EB]'
                : 'border border-transparent text-[#64748B] hover:text-[#1E293B]'
            }`}
          >
            Past Papers
          </button>
          <button
            type="button"
            onClick={() => setCategory('teacher')}
            className={`whitespace-nowrap rounded-md px-4 py-1.5 text-sm font-medium ${
              category === 'teacher'
                ? 'border border-[#DBEAFE] bg-[#FFFFFF] text-[#2563EB]'
                : 'border border-transparent text-[#64748B] hover:text-[#1E293B]'
            }`}
          >
            Teacher Papers
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
            <input
              type="text"
              placeholder="Search papers..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] py-2 pr-3 pl-9 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'All' | PaperStatus)}
            className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
          >
            <option value="All">All Statuses</option>
            <option value="Not Started">Not Started</option>
            <option value="In Progress">In Progress</option>
            <option value="Completed">Completed</option>
          </select>
        </div>
      </div>

      {showForm && (
        <form onSubmit={handleAdd} className="grid grid-cols-1 gap-4 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 md:grid-cols-3">
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-[#64748B]">Paper Name *</label>
            <input
              required
              value={paperName}
              onChange={(e) => setPaperName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#64748B]">Subject</label>
            <select
              value={subjectId}
              onChange={(e) => setSubjectId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            >
              {state.subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          {category === 'past' ? (
            <>
              <div>
                <label className="block text-xs font-medium text-[#64748B]">Year</label>
                <input
                  type="number"
                  value={year}
                  onChange={(e) => setYear(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#64748B]">Paper Number</label>
                <input
                  value={paperNumber}
                  onChange={(e) => setPaperNumber(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                />
              </div>
            </>
          ) : (
            <>
              <div>
                <label className="block text-xs font-medium text-[#64748B]">Teacher Name *</label>
                <input
                  required
                  value={teacherName}
                  onChange={(e) => setTeacherName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#64748B]">Date Received</label>
                <input
                  type="date"
                  value={dateReceived}
                  onChange={(e) => setDateReceived(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                />
              </div>
            </>
          )}
          <div>
            <label className="block text-xs font-medium text-[#64748B]">Status</label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value as PaperStatus)}
              className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            >
              <option value="Not Started">Not Started</option>
              <option value="In Progress">In Progress</option>
              <option value="Completed">Completed</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-[#64748B]">Marks Obtained</label>
            <input
              type="number"
              min="0"
              max="100"
              value={marks}
              onChange={(e) => setMarks(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#64748B]">PDF Filename</label>
            <input
              placeholder="e.g. Physics_2024_P1.pdf"
              value={pdfName}
              onChange={(e) => setPdfName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#64748B]">Notes</label>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
            />
          </div>
          <div className="flex items-end justify-end gap-2 md:col-span-3">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-4 py-2 text-sm font-medium text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#1E293B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
            >
              Save Paper
            </button>
          </div>
        </form>
      )}

      <div className="overflow-x-auto rounded-xl border border-[#DBEAFE] bg-[#FFFFFF]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] text-xs font-semibold text-[#64748B]">
            <tr>
              <th className="px-4 py-3">{category === 'past' ? 'Year' : 'Received'}</th>
              <th className="px-4 py-3">Paper Name</th>
              <th className="px-4 py-3">{category === 'past' ? 'Paper No.' : 'Teacher'}</th>
              <th className="px-4 py-3">Subject</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Marks</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EFF6FF]">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-sm text-[#64748B]">
                  No {category === 'past' ? 'past' : 'teacher'} papers yet. Use Scan PDF Folder to import an entire folder at once.
                </td>
              </tr>
            ) : (
              filtered.map((p) => (
                <tr key={p.id} className="hover:bg-[#F5F8FF]">
                  <td className="px-4 py-3 font-mono text-xs text-[#64748B] tabular-nums">
                    {category === 'past' ? p.year ?? '—' : p.date_received || '—'}
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-[#1E293B]">{p.paper_name}</div>
                    {(p.pdf_name || p.notes) && (
                      <div className="mt-0.5 text-xs text-[#64748B]">
                        {[p.pdf_name, p.notes].filter(Boolean).join(' · ')}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-[#1E293B]">
                    {category === 'past' ? p.paper_number || '—' : p.teacher_name || '—'}
                  </td>
                  <td className="px-4 py-3 text-[#1E293B]">{subjectName(p.subject_id)}</td>
                  <td className="px-4 py-3">
                    <select
                      aria-label={`Status for ${p.paper_name}`}
                      value={p.status}
                      onChange={(e) => handleStatusChange(p.id, e.target.value as PaperStatus)}
                      className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2 py-1 text-xs text-[#1E293B] focus:border-[#2563EB] focus:outline-none"
                    >
                      <option value="Not Started">Not Started</option>
                      <option value="In Progress">In Progress</option>
                      <option value="Completed">Completed</option>
                    </select>
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-xs text-[#1E293B] tabular-nums">
                    {p.marks_obtained != null ? `${p.marks_obtained}` : '—'}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => handleDelete(p.id)}
                      className="inline-flex items-center rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                      aria-label={`Delete ${p.paper_name}`}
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
  );
}
