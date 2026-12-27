import {useState, type ChangeEvent, type FormEvent} from 'react';
import {
  Check,
  Download,
  Eye,
  EyeOff,
  FileText,
  FolderSearch,
  Image as ImageIcon,
  Layers,
  Pencil,
  Plus,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';
import {scanPdfFileList, type ScannedPdfCandidate} from '../pdfScanner';
import {makeId, todayIso} from '../storage';
import {
  PAST_PAPER_YEARS,
  type AppStoreState,
  type PaperCategory,
  type PaperItem,
  type PaperStatus,
  type PracticeQuestion,
  type QuestionType,
} from '../types';
import {QUESTION_TYPES_BY_SUBJECT, getSlotCount, getSubjectVisual} from '../utils/gamification';

interface PapersViewProps {
  state: AppStoreState;
  onApplyState: (updater: (prev: AppStoreState) => AppStoreState) => void;
}

type PapersTab = 'past' | 'teacher' | 'practice';

export function PapersView({state, onApplyState}: PapersViewProps) {
  const isDark = state.settings.theme === 'dark';
  const [tab, setTab] = useState<PapersTab>('past');
  const [search, setSearch] = useState('');
  const [subjectFilter, setSubjectFilter] = useState('');
  const [yearFilter, setYearFilter] = useState<string>('All');
  const [statusFilter, setStatusFilter] = useState<'All' | PaperStatus>('All');
  const [showForm, setShowForm] = useState(false);
  const [editingPaperId, setEditingPaperId] = useState<string | null>(null);

  const [notice, setNotice] = useState('');
  const [ambiguousQueue, setAmbiguousQueue] = useState<
    Array<{item: ScannedPdfCandidate; subjectId: string; category: PaperCategory}>
  >([]);

  // Paper form state
  const [paperName, setPaperName] = useState('');
  const [subjectId, setSubjectId] = useState(state.subjects[0]?.id ?? 'subj-pure-math');
  const [year, setYear] = useState('2024');
  const [paperNumber, setPaperNumber] = useState('Paper I');
  const [teacherName, setTeacherName] = useState('');
  const [dateReceived, setDateReceived] = useState(todayIso());
  const [status, setStatus] = useState<PaperStatus>('Not Started');
  const [marks, setMarks] = useState('');
  const [pdfName, setPdfName] = useState('');
  const [notes, setNotes] = useState('');

  // Practice tab state
  const [pracSubject, setPracSubject] = useState('subj-pure-math');
  const [pracYear, setPracYear] = useState(2024);
  const [pracType, setPracType] = useState<QuestionType>('short');
  const [pracSearch, setPracSearch] = useState('');
  const [revealedIds, setRevealedIds] = useState<Set<string>>(() => new Set());
  const [showQModal, setShowQModal] = useState(false);
  const [editingQ, setEditingQ] = useState<PracticeQuestion | null>(null);

  // Question modal form state
  const [qNum, setQNum] = useState(1);
  const [qTitle, setQTitle] = useState('');
  const [qText, setQText] = useState('');
  const [optA, setOptA] = useState('');
  const [optB, setOptB] = useState('');
  const [optC, setOptC] = useState('');
  const [optD, setOptD] = useState('');
  const [qAns, setQAns] = useState('');
  const [qExp, setQExp] = useState('');
  const [qPdf, setQPdf] = useState('');
  const [qImg, setQImg] = useState('');
  const [qNotes, setQNotes] = useState('');

  const subjectName = (id: string) => state.subjects.find((s) => s.id === id)?.name ?? 'General';

  const handleSelectPracSubject = (sid: string) => {
    setPracSubject(sid);
    const allowed = QUESTION_TYPES_BY_SUBJECT[sid] || [{value: 'short' as QuestionType, label: 'Short'}];
    if (!allowed.some((t) => t.value === pracType)) {
      setPracType(allowed[0].value);
    }
  };

  // Filtered papers (Tab 1 & Tab 2)
  const activePaperCat: PaperCategory = tab === 'teacher' ? 'teacher' : 'past';
  const filteredPapers = state.papers.filter((p) => {
    if (p.category !== activePaperCat) return false;
    if (subjectFilter && p.subject_id !== subjectFilter) return false;
    if (activePaperCat === 'past' && yearFilter !== 'All' && String(p.year ?? '') !== yearFilter) return false;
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

  // Practice questions for active subject + year + type
  const pracAllForSelection = state.practice_questions.filter(
    (q) => q.subject_id === pracSubject && q.year === pracYear && q.question_type === pracType,
  );
  const pracByNumber = new Map<number, PracticeQuestion>();
  for (const q of pracAllForSelection) pracByNumber.set(q.question_number, q);

  const pracBoxCount = Math.max(
    getSlotCount(pracSubject, pracType),
    ...Array.from(pracByNumber.keys()),
  );
  const pracDoneNumbers = Array.from({length: pracBoxCount}, (_, i) => i + 1).filter(
    (n) => pracByNumber.get(n)?.is_completed,
  );
  const pracCompletedCount = pracDoneNumbers.length;
  const pracRemainingCount = Math.max(0, pracBoxCount - pracCompletedCount);
  const pracPct = pracBoxCount > 0 ? Math.round((pracCompletedCount / pracBoxCount) * 100) : 0;

  // Year summary counts for Year Selector Grid badges
  const yearSummaryMap = new Map<number, {done: number; total: number}>();
  const baseCountForType = getSlotCount(pracSubject, pracType);
  for (const yr of PAST_PAPER_YEARS) {
    const qs = state.practice_questions.filter(
      (q) => q.subject_id === pracSubject && q.year === yr && q.question_type === pracType,
    );
    const maxN = qs.reduce((m, q) => Math.max(m, q.question_number), 0);
    yearSummaryMap.set(yr, {
      done: qs.filter((q) => q.is_completed).length,
      total: Math.max(baseCountForType, maxN),
    });
  }

  // Detailed cards (entries with content or matching search)
  const pracQuestions = pracAllForSelection
    .filter((q) => {
      if (pracSearch.trim()) {
        const needle = pracSearch.trim().toLowerCase();
        return (
          q.title.toLowerCase().includes(needle) ||
          q.question_text.toLowerCase().includes(needle) ||
          q.notes.toLowerCase().includes(needle)
        );
      }
      return Boolean(
        q.title || q.question_text || q.correct_answer || q.explanation || q.pdf_name || q.image_name || q.notes,
      );
    })
    .sort((a, b) => a.question_number - b.question_number);

  const handleScanFolder = (e: ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const candidates = scanPdfFileList(files, state.subjects);
    if (candidates.length === 0) {
      setNotice('No PDF files were found in the selected folder.');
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
      onApplyState((prev) => ({...prev, papers: [...autoItems, ...prev.papers]}));
    }

    setAmbiguousQueue(needReview);
    setNotice(
      needReview.length > 0
        ? `Added ${autoItems.length} PDF(s) automatically. Confirm ${needReview.length} ambiguous file(s) below.`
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
    onApplyState((prev) => ({...prev, papers: [...resolved, ...prev.papers]}));
    setNotice(`Added ${resolved.length} reviewed PDF(s).`);
    setAmbiguousQueue([]);
  };

  const openAddPaperForm = () => {
    setEditingPaperId(null);
    setPaperName('');
    setSubjectId(state.subjects[0]?.id ?? 'subj-pure-math');
    setYear('2024');
    setPaperNumber('Paper I');
    setTeacherName('');
    setDateReceived(todayIso());
    setStatus('Not Started');
    setMarks('');
    setPdfName('');
    setNotes('');
    setShowForm(true);
  };

  const openEditPaper = (p: PaperItem) => {
    setEditingPaperId(p.id);
    setPaperName(p.paper_name);
    setSubjectId(p.subject_id);
    setYear(String(p.year ?? 2024));
    setPaperNumber(p.paper_number);
    setTeacherName(p.teacher_name);
    setDateReceived(p.date_received || todayIso());
    setStatus(p.status);
    setMarks(p.marks_obtained != null ? String(p.marks_obtained) : '');
    setPdfName(p.pdf_name);
    setNotes(p.notes);
    setShowForm(true);
  };

  const handleSavePaper = (e: FormEvent) => {
    e.preventDefault();
    if (!paperName.trim()) return;
    const item: PaperItem = {
      id: editingPaperId ?? makeId('pap'),
      category: activePaperCat,
      subject_id: subjectId,
      paper_name: paperName.trim(),
      year: activePaperCat === 'past' ? Number(year) || null : null,
      paper_number: activePaperCat === 'past' ? paperNumber.trim() : '',
      teacher_name: activePaperCat === 'teacher' ? teacherName.trim() : '',
      date_received: activePaperCat === 'teacher' ? dateReceived : '',
      pdf_name: pdfName.trim(),
      status,
      marks_obtained: marks.trim() !== '' ? Number(marks) : null,
      notes: notes.trim(),
    };
    onApplyState((prev) => ({
      ...prev,
      papers: editingPaperId
        ? prev.papers.map((p) => (p.id === editingPaperId ? item : p))
        : [item, ...prev.papers],
    }));
    setNotice(editingPaperId ? 'Paper updated.' : 'Paper added.');
    setShowForm(false);
    setEditingPaperId(null);
  };

  const handleDeletePaper = (id: string) => {
    onApplyState((prev) => ({...prev, papers: prev.papers.filter((p) => p.id !== id)}));
  };

  const handleStatusChange = (id: string, nextStatus: PaperStatus) => {
    onApplyState((prev) => ({
      ...prev,
      papers: prev.papers.map((p) => (p.id === id ? {...p, status: nextStatus} : p)),
    }));
  };

  // Practice Tab Handlers
  const handleToggleBoxNumber = (questionNumber: number) => {
    const nowIso = new Date().toISOString();
    const today = todayIso();
    onApplyState((prev) => {
      const existing = prev.practice_questions.find(
        (q) =>
          q.subject_id === pracSubject &&
          q.year === pracYear &&
          q.question_type === pracType &&
          q.question_number === questionNumber,
      );
      let targetQ: PracticeQuestion;
      let nextDone: boolean;
      let nextQuestions: PracticeQuestion[];
      if (existing) {
        nextDone = !existing.is_completed;
        targetQ = {...existing, is_completed: nextDone, completed_at: nextDone ? nowIso : null};
        nextQuestions = prev.practice_questions.map((q) => (q.id === existing.id ? targetQ : q));
      } else {
        nextDone = true;
        targetQ = {
          id: makeId('q'),
          subject_id: pracSubject,
          year: pracYear,
          question_type: pracType,
          question_number: questionNumber,
          title: '',
          question_text: '',
          option_a: '',
          option_b: '',
          option_c: '',
          option_d: '',
          correct_answer: '',
          explanation: '',
          selected_answer: '',
          pdf_name: '',
          image_name: '',
          is_completed: true,
          completed_at: nowIso,
          notes: '',
        };
        nextQuestions = [...prev.practice_questions, targetQ];
      }

      const nextDaily = prev.daily_practice_items.map((item) =>
        item.question_id === targetQ.id && item.practice_date === today
          ? {...item, is_completed: nextDone, completed_at: nextDone ? nowIso : null}
          : item,
      );
      const nextHistory = nextDone
        ? [
            ...prev.practice_history.filter((h) => h.question_id !== targetQ.id),
            {
              id: makeId('ph'),
              question_id: targetQ.id,
              subject_id: targetQ.subject_id,
              year: targetQ.year,
              question_type: targetQ.question_type,
              event_date: today,
              completed_at: nowIso,
            },
          ]
        : prev.practice_history.filter((h) => h.question_id !== targetQ.id);

      return {
        ...prev,
        practice_questions: nextQuestions,
        daily_practice_items: nextDaily,
        practice_history: nextHistory,
      };
    });
  };

  const handleBulkTick = (completed: boolean) => {
    const count = getSlotCount(pracSubject, pracType);
    const nowIso = new Date().toISOString();
    const today = todayIso();
    onApplyState((prev) => {
      const nextQuestions = [...prev.practice_questions];
      let nextHistory = [...prev.practice_history];
      const touchedIds = new Set<string>();

      for (let num = 1; num <= count; num += 1) {
        const idx = nextQuestions.findIndex(
          (q) =>
            q.subject_id === pracSubject &&
            q.year === pracYear &&
            q.question_type === pracType &&
            q.question_number === num,
        );
        let qRec: PracticeQuestion;
        if (idx >= 0) {
          qRec = {...nextQuestions[idx], is_completed: completed, completed_at: completed ? nowIso : null};
          nextQuestions[idx] = qRec;
        } else {
          qRec = {
            id: makeId('q'),
            subject_id: pracSubject,
            year: pracYear,
            question_type: pracType,
            question_number: num,
            title: '',
            question_text: '',
            option_a: '',
            option_b: '',
            option_c: '',
            option_d: '',
            correct_answer: '',
            explanation: '',
            selected_answer: '',
            pdf_name: '',
            image_name: '',
            is_completed: completed,
            completed_at: completed ? nowIso : null,
            notes: '',
          };
          nextQuestions.push(qRec);
        }
        touchedIds.add(qRec.id);
        nextHistory = nextHistory.filter((h) => h.question_id !== qRec.id);
        if (completed) {
          nextHistory.push({
            id: makeId('ph'),
            question_id: qRec.id,
            subject_id: qRec.subject_id,
            year: qRec.year,
            question_type: qRec.question_type,
            event_date: today,
            completed_at: nowIso,
          });
        }
      }
      const nextDaily = prev.daily_practice_items.map((item) =>
        touchedIds.has(item.question_id) && item.practice_date === today
          ? {...item, is_completed: completed, completed_at: completed ? nowIso : null}
          : item,
      );
      return {
        ...prev,
        practice_questions: nextQuestions,
        daily_practice_items: nextDaily,
        practice_history: nextHistory,
      };
    });
    setNotice(
      `Marked all ${count} questions for ${pracYear} (${pracType.toUpperCase()}) as ${completed ? 'completed' : 'not done'}.`,
    );
  };

  const handleInitSlots = () => {
    const count = getSlotCount(pracSubject, pracType);
    onApplyState((prev) => {
      const existingNums = new Set(
        prev.practice_questions
          .filter((q) => q.subject_id === pracSubject && q.year === pracYear && q.question_type === pracType)
          .map((q) => q.question_number),
      );
      const created: PracticeQuestion[] = [];
      for (let i = 1; i <= count; i += 1) {
        if (existingNums.has(i)) continue;
        created.push({
          id: makeId('q'),
          subject_id: pracSubject,
          year: pracYear,
          question_type: pracType,
          question_number: i,
          title: '',
          question_text: '',
          option_a: '',
          option_b: '',
          option_c: '',
          option_d: '',
          correct_answer: '',
          explanation: '',
          selected_answer: '',
          pdf_name: '',
          image_name: '',
          is_completed: false,
          completed_at: null,
          notes: '',
        });
      }
      setNotice(
        created.length > 0
          ? `Created ${created.length} blank ${pracType.toUpperCase()} tracker slot(s) for ${pracYear}.`
          : `All ${count} slots for ${pracYear} already exist.`,
      );
      return created.length > 0
        ? {...prev, practice_questions: [...prev.practice_questions, ...created]}
        : prev;
    });
  };

  const openAddQuestion = () => {
    const maxNum = pracQuestions.reduce((m, q) => Math.max(m, q.question_number), 0);
    setEditingQ(null);
    setQNum(maxNum + 1);
    setQTitle('');
    setQText('');
    setOptA('');
    setOptB('');
    setOptC('');
    setOptD('');
    setQAns('');
    setQExp('');
    setQPdf('');
    setQImg('');
    setQNotes('');
    setShowQModal(true);
  };

  const openEditQuestion = (q: PracticeQuestion) => {
    setEditingQ(q);
    setQNum(q.question_number);
    setQTitle(q.title);
    setQText(q.question_text);
    setOptA(q.option_a);
    setOptB(q.option_b);
    setOptC(q.option_c);
    setOptD(q.option_d);
    setQAns(q.correct_answer);
    setQExp(q.explanation);
    setQPdf(q.pdf_name);
    setQImg(q.image_name);
    setQNotes(q.notes);
    setShowQModal(true);
  };

  const handleSaveQuestion = (e: FormEvent) => {
    e.preventDefault();
    const record: PracticeQuestion = {
      id: editingQ?.id ?? makeId('q'),
      subject_id: editingQ?.subject_id ?? pracSubject,
      year: editingQ?.year ?? pracYear,
      question_type: editingQ?.question_type ?? pracType,
      question_number: Math.max(1, Number(qNum) || 1),
      title: qTitle.trim(),
      question_text: qText.trim(),
      option_a: pracType === 'mcq' ? optA.trim() : '',
      option_b: pracType === 'mcq' ? optB.trim() : '',
      option_c: pracType === 'mcq' ? optC.trim() : '',
      option_d: pracType === 'mcq' ? optD.trim() : '',
      correct_answer: qAns.trim().toUpperCase(),
      explanation: qExp.trim(),
      selected_answer: editingQ?.selected_answer ?? '',
      pdf_name: qPdf.trim(),
      image_name: qImg.trim(),
      is_completed: editingQ?.is_completed ?? false,
      completed_at: editingQ?.completed_at ?? null,
      notes: qNotes.trim(),
    };
    onApplyState((prev) => {
      const exists = prev.practice_questions.some((q) => q.id === record.id);
      return {
        ...prev,
        practice_questions: exists
          ? prev.practice_questions.map((q) => (q.id === record.id ? record : q))
          : [...prev.practice_questions, record],
      };
    });
    setShowQModal(false);
    setEditingQ(null);
    setNotice(editingQ ? 'Updated practice question.' : 'Saved practice question.');
  };

  const handleToggleQuestion = (q: PracticeQuestion) => {
    const nextDone = !q.is_completed;
    const nowIso = new Date().toISOString();
    const today = todayIso();
    onApplyState((prev) => {
      const nextQuestions = prev.practice_questions.map((item) =>
        item.id === q.id
          ? {...item, is_completed: nextDone, completed_at: nextDone ? nowIso : null}
          : item,
      );
      const nextDaily = prev.daily_practice_items.map((item) =>
        item.question_id === q.id && item.practice_date === today
          ? {...item, is_completed: nextDone, completed_at: nextDone ? nowIso : null}
          : item,
      );
      const nextHistory = nextDone
        ? [
            ...prev.practice_history.filter((h) => h.question_id !== q.id),
            {
              id: makeId('ph'),
              question_id: q.id,
              subject_id: q.subject_id,
              year: q.year,
              question_type: q.question_type,
              event_date: today,
              completed_at: nowIso,
            },
          ]
        : prev.practice_history.filter((h) => h.question_id !== q.id);
      return {
        ...prev,
        practice_questions: nextQuestions,
        daily_practice_items: nextDaily,
        practice_history: nextHistory,
      };
    });
  };

  const handlePickMcq = (qid: string, choice: string) => {
    onApplyState((prev) => ({
      ...prev,
      practice_questions: prev.practice_questions.map((q) =>
        q.id === qid ? {...q, selected_answer: choice} : q,
      ),
    }));
  };

  const handleDeleteQuestion = (qid: string) => {
    onApplyState((prev) => ({
      ...prev,
      practice_questions: prev.practice_questions.filter((q) => q.id !== qid),
      daily_practice_items: prev.daily_practice_items.filter((d) => d.question_id !== qid),
      practice_history: prev.practice_history.filter((h) => h.question_id !== qid),
    }));
  };

  const toggleReveal = (qid: string) => {
    setRevealedIds((prev) => {
      const next = new Set(prev);
      if (next.has(qid)) next.delete(qid);
      else next.add(qid);
      return next;
    });
  };

  const handleExportQuestionsCsv = () => {
    const cols = [
      'id',
      'subject',
      'year',
      'question_type',
      'question_number',
      'title',
      'question_text',
      'option_a',
      'option_b',
      'option_c',
      'option_d',
      'correct_answer',
      'explanation',
      'is_completed',
      'notes',
    ];
    const esc = (val: unknown) => `"${String(val ?? '').replace(/"/g, '""')}"`;
    const rows = state.practice_questions.map((q) =>
      [
        q.id,
        subjectName(q.subject_id),
        q.year,
        q.question_type,
        q.question_number,
        q.title,
        q.question_text,
        q.option_a,
        q.option_b,
        q.option_c,
        q.option_d,
        q.correct_answer,
        q.explanation,
        q.is_completed ? '1' : '0',
        q.notes,
      ]
        .map(esc)
        .join(','),
    );
    const blob = new Blob([`\uFEFF${cols.join(',')}\n${rows.join('\n')}`], {type: 'text/csv;charset=utf-8;'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'practice_questions.csv';
    a.click();
    URL.revokeObjectURL(url);
    setNotice(`Exported ${state.practice_questions.length} question(s) to CSV (UTF-8 BOM).`);
  };

  const handleImportQuestionsCsv = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const text = String(reader.result || '').replace(/^\uFEFF/, '');
      const lines = text.split(/\r?\n/).filter((l) => l.trim());
      if (lines.length < 2) {
        setNotice('CSV file is empty.');
        return;
      }
      const parseLine = (line: string): string[] => {
        const out: string[] = [];
        let cur = '';
        let inQ = false;
        for (let i = 0; i < line.length; i += 1) {
          const ch = line[i];
          if (ch === '"' && inQ && line[i + 1] === '"') {
            cur += '"';
            i += 1;
          } else if (ch === '"') {
            inQ = !inQ;
          } else if (ch === ',' && !inQ) {
            out.push(cur.trim());
            cur = '';
          } else {
            cur += ch;
          }
        }
        out.push(cur.trim());
        return out;
      };
      const headers = parseLine(lines[0]).map((h) => h.toLowerCase());
      let added = 0;
      let updated = 0;

      onApplyState((prev) => {
        const nextList = [...prev.practice_questions];
        for (let i = 1; i < lines.length; i += 1) {
          const vals = parseLine(lines[i]);
          const get = (k: string) => vals[headers.indexOf(k)] ?? '';
          const subjLabel = get('subject').toLowerCase();
          const subj =
            prev.subjects.find((s) => s.name.toLowerCase() === subjLabel || s.id === subjLabel) ??
            prev.subjects.find((s) => s.id === pracSubject);
          const yr = Number(get('year'));
          const qtype = get('question_type').toLowerCase() as QuestionType;
          const qn = Number(get('question_number'));
          if (!subj || !yr || yr < 2010 || yr > 2026 || !['short', 'mcq', 'structured'].includes(qtype) || !qn) {
            continue;
          }
          const idx = nextList.findIndex(
            (q) => q.subject_id === subj.id && q.year === yr && q.question_type === qtype && q.question_number === qn,
          );
          const rec: PracticeQuestion = {
            id: idx >= 0 ? nextList[idx].id : get('id') || makeId('q'),
            subject_id: subj.id,
            year: yr,
            question_type: qtype,
            question_number: qn,
            title: get('title'),
            question_text: get('question_text'),
            option_a: get('option_a'),
            option_b: get('option_b'),
            option_c: get('option_c'),
            option_d: get('option_d'),
            correct_answer: get('correct_answer').toUpperCase(),
            explanation: get('explanation'),
            selected_answer: idx >= 0 ? nextList[idx].selected_answer : '',
            pdf_name: idx >= 0 ? nextList[idx].pdf_name : '',
            image_name: idx >= 0 ? nextList[idx].image_name : '',
            is_completed: ['1', 'true', 'yes'].includes(get('is_completed').toLowerCase()),
            completed_at: idx >= 0 ? nextList[idx].completed_at : null,
            notes: get('notes'),
          };
          if (idx >= 0) {
            nextList[idx] = rec;
            updated += 1;
          } else {
            nextList.push(rec);
            added += 1;
          }
        }
        return {...prev, practice_questions: nextList};
      });
      setNotice(`CSV imported: ${added} added, ${updated} updated (duplicates merged).`);
    };
    reader.readAsText(file, 'utf-8');
    e.target.value = '';
  };

  const activeVis = getSubjectVisual(pracSubject, '', isDark);

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">Papers Library</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Full past papers (2010–2026), teacher papers, and interactive MCQ &amp; structured question practice.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-2 whitespace-nowrap rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-4 py-2 text-sm font-medium text-[#1E293B] transition-colors hover:bg-[#EFF6FF] hover:text-[#2563EB]">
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
            onClick={() => (tab === 'practice' ? openAddQuestion() : openAddPaperForm())}
            className="inline-flex items-center gap-2 whitespace-nowrap rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] hover:bg-[#1D4ED8]"
          >
            <Plus className="h-4 w-4" />
            {tab === 'practice' ? 'Add Question' : tab === 'teacher' ? 'Add Teacher Paper' : 'Add Past Paper'}
          </button>
        </div>
      </div>

      {notice && (
        <div className="rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] px-4 py-2.5 text-sm font-medium text-[#1E293B]">
          {notice}
        </div>
      )}

      {/* 3 Main Tabs */}
      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#DBEAFE] bg-[#F5F8FF] p-1.5 w-fit">
        {([
          {key: 'past', label: 'Full Past Papers'},
          {key: 'teacher', label: 'Teacher Papers'},
          {key: 'practice', label: 'Past Paper Practice (MCQ & Structured)'},
        ] as const).map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => {
              setTab(item.key);
              setShowForm(false);
            }}
            className={`whitespace-nowrap rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
              tab === item.key
                ? 'bg-[#2563EB] text-[#FFFFFF] shadow-sm'
                : 'text-[#64748B] hover:bg-[#DBEAFE] hover:text-[#1E293B]'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {/* Ambiguous folder scan review */}
      {ambiguousQueue.length > 0 && (
        <div className="space-y-3 rounded-2xl border border-[#2563EB] bg-[#FFFFFF] p-5 card-shadow">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-sm font-bold text-[#1E293B]">
              Confirm {ambiguousQueue.length} Ambiguous PDF(s)
            </h2>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setAmbiguousQueue([])}
                className="rounded-lg border border-[#DBEAFE] px-3 py-1.5 text-xs font-semibold text-[#64748B]"
              >
                Skip
              </button>
              <button
                type="button"
                onClick={handleSaveAmbiguous}
                className="rounded-lg bg-[#2563EB] px-3 py-1.5 text-xs font-semibold text-[#FFFFFF]"
              >
                Add Reviewed
              </button>
            </div>
          </div>
          <div className="overflow-x-auto rounded-lg border border-[#DBEAFE]">
            <table className="w-full text-left text-sm">
              <tbody className="divide-y divide-[#EFF6FF]">
                {ambiguousQueue.map((entry, idx) => (
                  <tr key={entry.item.id}>
                    <td className="px-3 py-2 font-mono text-xs">{entry.item.relativePath}</td>
                    <td className="px-3 py-2">
                      <select
                        value={entry.subjectId}
                        onChange={(e) =>
                          setAmbiguousQueue((prev) =>
                            prev.map((row, i) => (i === idx ? {...row, subjectId: e.target.value} : row)),
                          )
                        }
                        className="rounded-lg border border-[#DBEAFE] px-2 py-1 text-xs"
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
                        onChange={(e) =>
                          setAmbiguousQueue((prev) =>
                            prev.map((row, i) =>
                              i === idx ? {...row, category: e.target.value as PaperCategory} : row,
                            ),
                          )
                        }
                        className="rounded-lg border border-[#DBEAFE] px-2 py-1 text-xs"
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

      {/* ==================== TAB 1 & TAB 2: FULL PAST PAPERS & TEACHER PAPERS ==================== */}
      {tab !== 'practice' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
              <input
                type="text"
                placeholder={tab === 'past' ? 'Search full past papers...' : 'Search by paper or teacher...'}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] py-2 pr-3 pl-9 text-sm focus:border-[#2563EB] focus:outline-none"
              />
            </div>
            <select
              value={subjectFilter}
              onChange={(e) => setSubjectFilter(e.target.value)}
              className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm"
            >
              <option value="">All Subjects</option>
              {state.subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            {tab === 'past' && (
              <select
                value={yearFilter}
                onChange={(e) => setYearFilter(e.target.value)}
                className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm"
              >
                <option value="All">All Years (2010–2026)</option>
                {[...PAST_PAPER_YEARS].reverse().map((yr) => (
                  <option key={yr} value={String(yr)}>
                    {yr}
                  </option>
                ))}
              </select>
            )}
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as 'All' | PaperStatus)}
              className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-sm"
            >
              <option value="All">All Statuses</option>
              <option value="Not Started">Not Started</option>
              <option value="In Progress">In Progress</option>
              <option value="Completed">Completed</option>
            </select>
          </div>

          {showForm && (
            <form
              onSubmit={handleSavePaper}
              className="grid grid-cols-1 gap-4 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow md:grid-cols-3"
            >
              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-[#64748B]">Paper Name *</label>
                <input
                  required
                  value={paperName}
                  onChange={(e) => setPaperName(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Subject</label>
                <select
                  value={subjectId}
                  onChange={(e) => setSubjectId(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                >
                  {state.subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              {tab === 'past' ? (
                <>
                  <div>
                    <label className="block text-xs font-semibold text-[#64748B]">Year (2010–2026)</label>
                    <select
                      value={year}
                      onChange={(e) => setYear(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                    >
                      {[...PAST_PAPER_YEARS].reverse().map((yr) => (
                        <option key={yr} value={String(yr)}>
                          {yr}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#64748B]">Paper Number</label>
                    <input
                      value={paperNumber}
                      onChange={(e) => setPaperNumber(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                    />
                  </div>
                </>
              ) : (
                <>
                  <div>
                    <label className="block text-xs font-semibold text-[#64748B]">Teacher Name *</label>
                    <input
                      required
                      value={teacherName}
                      onChange={(e) => setTeacherName(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#64748B]">Received Date</label>
                    <input
                      type="date"
                      value={dateReceived}
                      onChange={(e) => setDateReceived(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                    />
                  </div>
                </>
              )}
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Status</label>
                <select
                  value={status}
                  onChange={(e) => setStatus(e.target.value as PaperStatus)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                >
                  <option value="Not Started">Not Started</option>
                  <option value="In Progress">In Progress</option>
                  <option value="Completed">Completed</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Marks</label>
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={marks}
                  onChange={(e) => setMarks(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">PDF Attachment Name</label>
                <input
                  placeholder="e.g. Physics_2024_P1.pdf"
                  value={pdfName}
                  onChange={(e) => setPdfName(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Notes</label>
                <input
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
              <div className="flex items-end justify-end gap-2 md:col-span-3">
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="rounded-xl border border-[#DBEAFE] px-4 py-2 text-sm font-medium text-[#64748B]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF]"
                >
                  {editingPaperId ? 'Update Paper' : 'Save Paper'}
                </button>
              </div>
            </form>
          )}

          <div className="overflow-x-auto rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] card-shadow">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#DBEAFE] bg-[#F5F8FF] text-xs font-semibold text-[#64748B]">
                <tr>
                  <th className="px-4 py-3">{tab === 'past' ? 'Year' : 'Received'}</th>
                  <th className="px-4 py-3">Paper Name</th>
                  <th className="px-4 py-3">{tab === 'past' ? 'Number' : 'Teacher'}</th>
                  <th className="px-4 py-3">Subject</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Marks</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFF6FF]">
                {filteredPapers.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-sm text-[#64748B]">
                      No {tab === 'past' ? 'full past' : 'teacher'} papers match your filters.
                    </td>
                  </tr>
                ) : (
                  filteredPapers.map((p) => {
                    const vis = getSubjectVisual(p.subject_id, subjectName(p.subject_id), isDark);
                    return (
                      <tr key={p.id} className="hover:bg-[#F5F8FF]">
                        <td className="px-4 py-3 font-mono text-xs font-semibold tabular-nums text-[#64748B]">
                          {tab === 'past' ? p.year ?? '—' : p.date_received || '—'}
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-[#1E293B]">{p.paper_name}</div>
                          {(p.pdf_name || p.notes) && (
                            <div className="mt-0.5 text-xs text-[#64748B]">
                              {[p.pdf_name, p.notes].filter(Boolean).join(' · ')}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-3 text-[#1E293B]">
                          {tab === 'past' ? p.paper_number || '—' : p.teacher_name || '—'}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className="inline-flex items-center rounded-lg px-2.5 py-1 text-xs font-bold"
                            style={{
                              backgroundColor: vis.soft,
                              color: vis.text,
                              border: `1px solid ${vis.border}`,
                            }}
                          >
                            {vis.short}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <select
                            aria-label={`Status for ${p.paper_name}`}
                            value={p.status}
                            onChange={(e) => handleStatusChange(p.id, e.target.value as PaperStatus)}
                            className="rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2 py-1 text-xs"
                          >
                            <option value="Not Started">Not Started</option>
                            <option value="In Progress">In Progress</option>
                            <option value="Completed">Completed</option>
                          </select>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-xs font-bold tabular-nums">
                          {p.marks_obtained != null ? p.marks_obtained : '—'}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => openEditPaper(p)}
                              className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                              aria-label={`Edit ${p.paper_name}`}
                            >
                              <Pencil className="h-4 w-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeletePaper(p.id)}
                              className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                              aria-label={`Delete ${p.paper_name}`}
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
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

      {/* ==================== TAB 3: PAST PAPER PRACTICE (MCQ & STRUCTURED) ==================== */}
      {tab === 'practice' && (
        <div className="space-y-4">
          {/* Step 1: Subject -> Step 2: Year Grid -> Step 3: Question Type Pills */}
          <div className="space-y-4 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 card-shadow">
            {/* 1. Subject Selector */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-wide text-[#64748B] mr-1">1. Subject:</span>
                {state.subjects.slice(0, 4).map((s) => {
                  const vis = getSubjectVisual(s.id, s.name, isDark);
                  const active = s.id === pracSubject;
                  return (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => handleSelectPracSubject(s.id)}
                      className="rounded-xl px-4 py-2 text-sm font-bold transition-all"
                      style={
                        active
                          ? {backgroundColor: vis.color, color: '#FFFFFF', border: `1px solid ${vis.color}`}
                          : {backgroundColor: vis.soft, color: vis.text, border: `1px solid ${vis.border}`}
                      }
                    >
                      {vis.short}
                    </button>
                  );
                })}
              </div>
              <div
                className="rounded-xl px-3.5 py-1.5 text-xs font-bold tabular-nums"
                style={{
                  backgroundColor: activeVis.soft,
                  color: activeVis.text,
                  border: `1px solid ${activeVis.border}`,
                }}
              >
                {activeVis.short} {pracYear}: {pracCompletedCount} / {pracBoxCount} ({pracPct}%)
              </div>
            </div>

            {/* 2. Easy One-Click Year Selector Grid (2026–2010) */}
            <div>
              <p className="mb-2 text-xs font-bold uppercase tracking-wide text-[#64748B]">
                2. Select Year (2010–2026)
              </p>
              <div className="grid grid-cols-4 gap-2 sm:grid-cols-6 md:grid-cols-9">
                {[...PAST_PAPER_YEARS].reverse().map((yr) => {
                  const info = yearSummaryMap.get(yr) ?? {done: 0, total: baseCountForType};
                  const active = yr === pracYear;
                  const allDone = info.done >= info.total && info.total > 0;
                  return (
                    <button
                      key={yr}
                      type="button"
                      onClick={() => setPracYear(yr)}
                      className="flex flex-col items-center justify-center rounded-xl px-2 py-2 text-xs font-bold tabular-nums transition-all"
                      style={
                        active
                          ? {
                              backgroundColor: activeVis.color,
                              color: '#FFFFFF',
                              border: `2px solid ${activeVis.color}`,
                            }
                          : allDone
                            ? {
                                backgroundColor: isDark ? '#064E3B' : '#ECFDF5',
                                color: isDark ? '#6EE7B7' : '#15803D',
                                border: '1px solid #22C55E',
                              }
                            : info.done > 0
                              ? {
                                  backgroundColor: activeVis.soft,
                                  color: activeVis.text,
                                  border: `1px solid ${activeVis.border}`,
                                }
                              : {
                                  backgroundColor: isDark ? '#121216' : '#F8FAFC',
                                  color: isDark ? '#FAFAFA' : '#1E293B',
                                  border: `1px solid ${isDark ? '#27272A' : '#E2E8F0'}`,
                                }
                      }
                    >
                      <span>{yr}</span>
                      {info.done > 0 && (
                        <span className={`text-[10px] font-semibold ${active ? 'text-white/90' : ''}`}>
                          {info.done}/{info.total}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 3. Question Type Pills */}
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-xs font-bold uppercase tracking-wide text-[#64748B] mr-1">
                3. Question Type:
              </span>
              {(QUESTION_TYPES_BY_SUBJECT[pracSubject] || []).map((t) => {
                const active = t.value === pracType;
                const countForType = getSlotCount(pracSubject, t.value);
                return (
                  <button
                    key={t.value}
                    type="button"
                    onClick={() => setPracType(t.value)}
                    className="rounded-xl px-4 py-2 text-sm font-bold transition-all"
                    style={
                      active
                        ? {backgroundColor: activeVis.color, color: '#FFFFFF', border: `1px solid ${activeVis.color}`}
                        : {
                            backgroundColor: isDark ? '#121216' : '#F8FAFC',
                            color: isDark ? '#FAFAFA' : '#1E293B',
                            border: `1px solid ${isDark ? '#27272A' : '#CBD5E1'}`,
                          }
                    }
                  >
                    {t.label} ({countForType})
                  </button>
                );
              })}
            </div>
          </div>

          {/* 4. Numbered Tick Box Grid (50 MCQ / 10 Short / 4 Structured) */}
          <div className="space-y-3 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 card-shadow">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-[#1E293B] tabular-nums">
                  {activeVis.short} · {pracYear} · {pracType.toUpperCase()} — {pracCompletedCount} / {pracBoxCount}{' '}
                  Completed ({pracPct}%)
                </h2>
                <p className="text-xs text-[#64748B]">
                  {pracRemainingCount > 0
                    ? `${pracRemainingCount} remaining — click any numbered box to tick or untick it instantly.`
                    : 'All questions completed for this paper!'}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleBulkTick(true)}
                  className="rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] px-3 py-1.5 text-xs font-bold text-[#2563EB] hover:bg-[#DBEAFE]"
                >
                  Tick All
                </button>
                <button
                  type="button"
                  onClick={() => handleBulkTick(false)}
                  className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-xs font-semibold text-[#64748B] hover:bg-[#F5F8FF]"
                >
                  Clear All
                </button>
              </div>
            </div>

            <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#EFF6FF]">
              <div
                className="h-full rounded-full transition-all duration-300"
                style={{width: `${pracPct}%`, backgroundColor: pracPct >= 100 ? '#22C55E' : activeVis.color}}
              />
            </div>

            <div
              className={`grid gap-2.5 ${
                pracType === 'mcq'
                  ? 'grid-cols-5 sm:grid-cols-10'
                  : pracType === 'structured'
                    ? 'grid-cols-2 sm:grid-cols-4'
                    : 'grid-cols-5'
              }`}
            >
              {Array.from({length: pracBoxCount}, (_, i) => i + 1).map((num) => {
                const rec = pracByNumber.get(num);
                const checked = Boolean(rec?.is_completed);
                return (
                  <button
                    key={num}
                    type="button"
                    onClick={() => handleToggleBoxNumber(num)}
                    title={`${activeVis.short} ${pracYear} ${pracType.toUpperCase()} Q${num} — ${
                      checked ? 'Completed (click to untick)' : 'Not done (click to tick)'
                    }`}
                    className={`flex items-center justify-center gap-1.5 rounded-xl font-bold tabular-nums transition-all hover:scale-[1.03] active:scale-[0.98] ${
                      pracType === 'structured' ? 'h-14 text-sm' : 'h-12 text-sm'
                    }`}
                    style={
                      checked
                        ? {
                            backgroundColor: activeVis.color,
                            color: '#FFFFFF',
                            border: `2px solid ${activeVis.color}`,
                          }
                        : {
                            backgroundColor: isDark ? '#121216' : '#F8FAFC',
                            color: isDark ? '#FAFAFA' : '#1E293B',
                            border: `1.5px solid ${isDark ? '#27272A' : '#CBD5E1'}`,
                          }
                    }
                  >
                    {checked && <Check className="h-4 w-4 shrink-0" />}
                    <span>{pracType === 'structured' ? `Question ${num}` : num}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Detailed Question Entries & CSV Toolbar */}
          <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-3.5 card-shadow">
            <div className="relative flex-1 min-w-[180px]">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-[#64748B]" />
              <input
                type="text"
                placeholder="Search detailed questions or notes..."
                value={pracSearch}
                onChange={(e) => setPracSearch(e.target.value)}
                className="w-full rounded-xl border border-[#DBEAFE] py-2 pr-3 pl-9 text-sm"
              />
            </div>
            <button
              type="button"
              onClick={handleInitSlots}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#F5F8FF] px-3.5 py-2 text-xs font-bold text-[#1E293B] hover:bg-[#EFF6FF]"
            >
              <Layers className="h-3.5 w-3.5 text-[#2563EB]" />
              Initialize Detailed Slots ({getSlotCount(pracSubject, pracType)})
            </button>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold hover:bg-[#EFF6FF]">
              <Upload className="h-3.5 w-3.5 text-[#2563EB]" />
              Import CSV
              <input type="file" accept=".csv" onChange={handleImportQuestionsCsv} className="sr-only" />
            </label>
            <button
              type="button"
              onClick={handleExportQuestionsCsv}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-2 text-xs font-semibold hover:bg-[#EFF6FF]"
            >
              <Download className="h-3.5 w-3.5 text-[#2563EB]" />
              Export CSV
            </button>
          </div>

          {/* Optional Detailed Question Cards (when content exists) */}
          {pracQuestions.length > 0 && (
            <div className="space-y-3">
              <h3 className="text-sm font-bold text-[#1E293B]">
                Detailed Question Entries ({pracQuestions.length})
              </h3>
              {pracQuestions.map((q) => {
                const revealed = revealedIds.has(q.id);
                return (
                  <div
                    key={q.id}
                    className="rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 card-shadow transition-colors"
                    style={{borderLeftWidth: 4, borderLeftColor: q.is_completed ? '#22C55E' : activeVis.color}}
                  >
                    <div className="flex flex-wrap items-center gap-3">
                      <input
                        type="checkbox"
                        checked={q.is_completed}
                        onChange={() => handleToggleQuestion(q)}
                        className="h-4 w-4 accent-[#22C55E] cursor-pointer"
                        aria-label={`Mark Q${q.question_number} complete`}
                      />
                      <span
                        className="rounded-lg px-2.5 py-0.5 text-xs font-bold tabular-nums"
                        style={{
                          backgroundColor: activeVis.soft,
                          color: activeVis.text,
                          border: `1px solid ${activeVis.border}`,
                        }}
                      >
                        Q{q.question_number}
                      </span>
                      <span
                        className={`flex-1 text-sm font-semibold ${
                          q.is_completed ? 'line-through text-[#64748B]' : 'text-[#1E293B]'
                        }`}
                      >
                        {q.title || `${activeVis.short} ${q.year} ${q.question_type.toUpperCase()} #${q.question_number}`}
                      </span>
                      {q.pdf_name && (
                        <span className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] px-2 py-0.5 text-[11px] text-[#64748B]">
                          <FileText className="h-3 w-3" /> {q.pdf_name}
                        </span>
                      )}
                      {q.image_name && (
                        <span className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] px-2 py-0.5 text-[11px] text-[#64748B]">
                          <ImageIcon className="h-3 w-3" /> {q.image_name}
                        </span>
                      )}
                      {(q.correct_answer || q.explanation) && (
                        <button
                          type="button"
                          onClick={() => toggleReveal(q.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#DBEAFE] px-2.5 py-1 text-xs font-semibold hover:bg-[#EFF6FF]"
                        >
                          {revealed ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                          {revealed ? 'Hide' : 'Show'} Answer
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => openEditQuestion(q)}
                        className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                        aria-label={`Edit Q${q.question_number}`}
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteQuestion(q.id)}
                        className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                        aria-label={`Delete Q${q.question_number}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>

                    {q.question_text && (
                      <p className="mt-2 pl-7 text-sm text-[#64748B] whitespace-pre-wrap">{q.question_text}</p>
                    )}

                    {q.question_type === 'mcq' && (
                      <div className="mt-3 flex flex-wrap gap-2 pl-7">
                        {(['A', 'B', 'C', 'D'] as const).map((opt) => {
                          const text = q[`option_${opt.toLowerCase()}` as 'option_a' | 'option_b' | 'option_c' | 'option_d'];
                          const selected = q.selected_answer === opt;
                          return (
                            <button
                              key={opt}
                              type="button"
                              onClick={() => handlePickMcq(q.id, opt)}
                              className={`rounded-xl px-3 py-1.5 text-xs font-bold transition-colors border ${
                                selected
                                  ? 'bg-[#2563EB] text-[#FFFFFF] border-[#2563EB]'
                                  : 'bg-[#F5F8FF] text-[#1E293B] border-[#DBEAFE] hover:bg-[#EFF6FF]'
                              }`}
                            >
                              {text ? `${opt}: ${text}` : opt}
                            </button>
                          );
                        })}
                      </div>
                    )}

                    {revealed && (q.correct_answer || q.explanation) && (
                      <div className="mt-3 ml-7 rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] p-3 text-xs text-[#1E293B]">
                        <p className="font-bold">Correct Answer: {q.correct_answer || '—'}</p>
                        {q.explanation && <p className="mt-1 text-[#64748B]">{q.explanation}</p>}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Question Add/Edit Modal */}
      {showQModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <form
            onSubmit={handleSaveQuestion}
            className="w-full max-w-xl max-h-[90vh] overflow-y-auto space-y-3 rounded-2xl border border-[#DBEAFE] bg-[#FFFFFF] p-6 card-shadow"
          >
            <h2 className="text-lg font-bold text-[#1E293B]">
              {editingQ ? 'Edit Practice Question' : 'Add Practice Question'}
            </h2>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Question #</label>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={qNum}
                  onChange={(e) => setQNum(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Short Title</label>
                <input
                  value={qTitle}
                  onChange={(e) => setQTitle(e.target.value)}
                  placeholder="Optional label"
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#64748B]">Question Text (Sinhala / English)</label>
              <textarea
                rows={3}
                value={qText}
                onChange={(e) => setQText(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
              />
            </div>
            {pracType === 'mcq' && (
              <div className="grid grid-cols-2 gap-2">
                <input
                  placeholder="Option A"
                  value={optA}
                  onChange={(e) => setOptA(e.target.value)}
                  className="rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
                <input
                  placeholder="Option B"
                  value={optB}
                  onChange={(e) => setOptB(e.target.value)}
                  className="rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
                <input
                  placeholder="Option C"
                  value={optC}
                  onChange={(e) => setOptC(e.target.value)}
                  className="rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
                <input
                  placeholder="Option D"
                  value={optD}
                  onChange={(e) => setOptD(e.target.value)}
                  className="rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Correct Answer</label>
                <input
                  placeholder={pracType === 'mcq' ? 'A / B / C / D' : 'Answer summary'}
                  value={qAns}
                  onChange={(e) => setQAns(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Notes</label>
                <input
                  value={qNotes}
                  onChange={(e) => setQNotes(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#64748B]">Explanation</label>
              <textarea
                rows={2}
                value={qExp}
                onChange={(e) => setQExp(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">PDF Attachment Label</label>
                <input
                  placeholder="e.g. Physics_2024_Q12.pdf"
                  value={qPdf}
                  onChange={(e) => setQPdf(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#64748B]">Image Attachment Label</label>
                <input
                  placeholder="e.g. Diagram_Q12.png"
                  value={qImg}
                  onChange={(e) => setQImg(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DBEAFE] px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowQModal(false)}
                className="rounded-xl border border-[#DBEAFE] px-4 py-2 text-sm font-medium text-[#64748B]"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF]"
              >
                Save Question
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
