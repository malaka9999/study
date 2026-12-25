import type {PaperCategory, Subject} from './types';

export interface ScannedPdfCandidate {
  id: string;
  relativePath: string;
  paperName: string;
  pdfName: string;
  subjectId: string | null;
  category: PaperCategory | null;
  year: number | null;
  paperNumber: string;
  isAmbiguous: boolean;
  reasons: string[];
}

const YEAR_RE = /(?<!\d)(19\d{2}|20\d{2})(?!\d)/;
const PAPER_NO_RE = /(?:paper|part|(?<![a-z])p)\s*[-_.]?\s*(i{1,2}|[12])(?![a-z0-9])/i;

const SUBJECT_KEYWORDS: Array<{name: string; words: string[]}> = [
  {name: 'Pure Mathematics', words: ['pure math', 'pure_math', 'pure', 'calculus', 'algebra', 'trigonometry']},
  {name: 'Applied Mathematics', words: ['applied math', 'applied_math', 'applied', 'mechanics', 'statics', 'dynamics']},
  {name: 'Physics', words: ['physics', 'phy', 'optics', 'waves', 'electronics', 'thermal']},
  {name: 'ICT', words: ['ict', 'computing', 'database', 'sql', 'network', 'programming', 'python']},
];

const TEACHER_WORDS = ['teacher', 'class', 'mock', 'model', 'revision', 'term', 'sir', 'miss', 'mrs', 'mr', 'tute'];
const PAST_WORDS = ['past', 'al ', 'a-l', 'a_l', 'gce', 'national', 'exam'];

export function scanPdfFileList(files: FileList, subjects: Subject[]): ScannedPdfCandidate[] {
  const candidates: ScannedPdfCandidate[] = [];
  const byLower = new Map(subjects.map((s) => [s.name.toLowerCase(), s]));

  for (let i = 0; i < files.length; i++) {
    const file = files[i];
    if (!file.name.toLowerCase().endsWith('.pdf')) continue;

    const rel = (file as File & {webkitRelativePath?: string}).webkitRelativePath || file.name;
    const stem = file.name.replace(/\.pdf$/i, '');
    const haystack = `${rel} ${stem}`.toLowerCase();

    let detectedSubject: Subject | null = null;
    for (const entry of SUBJECT_KEYWORDS) {
      if (entry.words.some((w) => haystack.includes(w))) {
        const match = byLower.get(entry.name.toLowerCase());
        if (match) {
          detectedSubject = match;
          break;
        }
      }
    }
    if (!detectedSubject) {
      detectedSubject = subjects.find((s) => haystack.includes(s.name.toLowerCase())) ?? null;
    }

    const yearMatch = haystack.match(YEAR_RE);
    const year = yearMatch ? Number(yearMatch[1]) : null;
    const isTeacher = TEACHER_WORDS.some((w) => haystack.includes(w));
    const isPast = PAST_WORDS.some((w) => haystack.includes(w));

    let category: PaperCategory | null = null;
    if (isTeacher && !isPast) category = 'teacher';
    else if (isPast && !isTeacher) category = 'past';
    else if (year && !isTeacher) category = 'past';

    const pMatch = stem.match(PAPER_NO_RE);
    const paperNumber = pMatch
      ? ['1', 'I'].includes(pMatch[1].toUpperCase())
        ? 'Paper I'
        : 'Paper II'
      : '';

    const reasons: string[] = [];
    if (!detectedSubject) reasons.push('Subject unclear');
    if (!category) reasons.push('Category unclear');

    candidates.push({
      id: `scan-${i}-${file.name}`,
      relativePath: rel,
      paperName: stem.replace(/_+/g, ' ').trim() || file.name,
      pdfName: file.name,
      subjectId: detectedSubject?.id ?? null,
      category,
      year,
      paperNumber,
      isAmbiguous: reasons.length > 0,
      reasons,
    });
  }

  return candidates;
}
