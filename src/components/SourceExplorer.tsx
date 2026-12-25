import {useEffect, useState} from 'react';
import {Check, Copy, Download, FileCode, FolderOpen} from 'lucide-react';

interface DesktopFile {
  path: string;
  size: number;
  category: string;
}

const TEMPLATES = [
  {name: 'daily_tasks_template.csv', label: 'Daily Tasks Template'},
  {name: 'online_classes_template.csv', label: 'Online Classes Template'},
  {name: 'past_papers_template.csv', label: 'Past Papers Template'},
  {name: 'teacher_papers_template.csv', label: 'Teacher Papers Template'},
  {name: 'study_timetable_template.csv', label: 'Study Timetable Template'},
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

export function SourceExplorer() {
  const [files, setFiles] = useState<DesktopFile[]>([]);
  const [selectedPath, setSelectedPath] = useState('main.py');
  const [content, setContent] = useState('');
  const [loadingList, setLoadingList] = useState(true);
  const [loadingFile, setLoadingFile] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let active = true;
    fetch('/api/desktop-files')
      .then((res) => {
        if (!res.ok) throw new Error('Unable to load Python project files.');
        return res.json();
      })
      .then((data: {files: DesktopFile[]}) => {
        if (!active) return;
        setFiles(data.files);
        setLoadingList(false);
        const preferred = data.files.find((f) => f.path === 'main.py')?.path ?? data.files[0]?.path;
        if (preferred) setSelectedPath(preferred);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Failed to load file tree.');
        setLoadingList(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedPath) return;
    let active = true;
    setLoadingFile(true);
    fetch(`/api/desktop-file?path=${encodeURIComponent(selectedPath)}`)
      .then((res) => {
        if (!res.ok) throw new Error('Unable to read file.');
        return res.json();
      })
      .then((data: {content: string}) => {
        if (!active) return;
        setContent(data.content);
        setLoadingFile(false);
      })
      .catch((err) => {
        if (!active) return;
        setContent('');
        setError(err instanceof Error ? err.message : 'Read error.');
        setLoadingFile(false);
      });
    return () => {
      active = false;
    };
  }, [selectedPath]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  const grouped = files.reduce<Record<string, DesktopFile[]>>((acc, file) => {
    if (!acc[file.category]) acc[file.category] = [];
    acc[file.category].push(file);
    return acc;
  }, {});

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1E293B]">Python Source & Windows Build</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Complete Python 3.11+, PySide6, SQLite, CSV, and PDF scanner source code ready for PyInstaller EXE packaging.
          </p>
        </div>
        <a
          href="/api/download-zip"
          className="inline-flex items-center gap-2 whitespace-nowrap rounded-lg bg-[#2563EB] px-4 py-2 text-sm font-semibold text-[#FFFFFF] transition-colors hover:bg-[#1D4ED8]"
        >
          <Download className="h-4 w-4" />
          Download Windows Source (.zip)
        </a>
      </div>

      {error && (
        <div className="rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] px-4 py-3 text-sm text-[#1E293B]">
          Notice: {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-5 md:grid-cols-3">
        <div>
          <p className="text-xs font-medium text-[#64748B]">Option A — Auto Build via GitHub Actions</p>
          <pre className="mt-2 overflow-x-auto rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] p-3 font-mono text-xs text-[#1E293B]">
{`# Included workflow builds on windows-latest:
.github/workflows/build-windows-installer.yml
# Output artifacts:
ALStudyManager-Setup-2.0.0.exe
ALStudyManager-Windows-Portable-2.0.0.zip`}
          </pre>
        </div>
        <div>
          <p className="text-xs font-medium text-[#64748B]">Option B — Local Windows Build &amp; Test</p>
          <pre className="mt-2 overflow-x-auto rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] p-3 font-mono text-xs text-[#1E293B]">
{`cd ALStudyManager
build_windows.bat
# Runs tests, PyInstaller EXE build,
# --smoke-test & Inno Setup compiler`}
          </pre>
        </div>
        <div>
          <p className="text-xs font-medium text-[#64748B]">Installer &amp; Safe AppData Storage</p>
          <pre className="mt-2 overflow-x-auto rounded-lg border border-[#DBEAFE] bg-[#F5F8FF] p-3 font-mono text-xs text-[#1E293B]">
{`installer/ALStudyManager.iss
assets/icon.ico (16-256px)
Data: %LOCALAPPDATA%\\ALStudyManager\\
Shortcuts: Start Menu + Desktop`}
          </pre>
        </div>
      </div>

      <div className="rounded-xl border border-[#DBEAFE] bg-[#EFF6FF] p-5">
        <h2 className="text-sm font-bold text-[#1E293B]">
          GitHub Actions හරහා Setup.exe හදන පියවර (Repository: AL-Study-Manager)
        </h2>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-xs leading-relaxed text-[#1E293B]">
          <li>GitHub වෙත Login වී <strong>AL-Study-Manager</strong> නමින් New Repository එකක් හදන්න.</li>
          <li>ඉහත ZIP එක Download කර Extract කරන්න.</li>
          <li>Extract කළ <strong>ALStudyManager</strong> Folder එක ඇතුළත සියලු Files (<strong>.github</strong> Folder එක ඇතුළුව) GitHub Repository එකට Upload කරන්න.</li>
          <li><strong>Actions</strong> Tab → <strong>Build Windows Installer (EXE &amp; Setup.exe)</strong> → <strong>Run workflow</strong> Click කරන්න.</li>
          <li>Build එක අවසන් වූ පසු Artifacts වලින් <strong>ALStudyManager-Windows-Installer</strong> Download කරගෙන <strong>Setup.exe</strong> Run කරන්න.</li>
        </ol>
        <p className="mt-2 text-[11px] text-[#64748B]">
          Tip: Browser Drag &amp; Drop කරන විට Windows Hidden Folder (<code>.github</code>) මඟහැරුණොත්, GitHub හි{' '}
          <strong>Add file → Create new file</strong> මගින් <code>.github/workflows/build-windows-installer.yml</code>{' '}
          එක් කරන්න.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <aside className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-4 lg:col-span-4">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#1E293B]">
            <FolderOpen className="h-4 w-4 text-[#2563EB]" />
            Project Files ({files.length})
          </div>
          {loadingList ? (
            <p className="py-4 text-sm text-[#64748B]">Loading project files...</p>
          ) : (
            <div className="max-h-[460px] space-y-4 overflow-y-auto pr-1">
              {Object.entries(grouped).map(([category, items]) => (
                <div key={category}>
                  <p className="mb-1.5 text-xs font-semibold text-[#64748B]">{category}</p>
                  <div className="space-y-0.5">
                    {items.map((file) => {
                      const active = file.path === selectedPath;
                      return (
                        <button
                          key={file.path}
                          type="button"
                          onClick={() => setSelectedPath(file.path)}
                          className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors ${
                            active
                              ? 'border border-[#DBEAFE] bg-[#EFF6FF] font-semibold text-[#2563EB]'
                              : 'border border-transparent text-[#1E293B] hover:bg-[#F5F8FF] hover:text-[#2563EB]'
                          }`}
                        >
                          <span className="flex min-w-0 items-center gap-2 truncate">
                            <FileCode className="h-3.5 w-3.5 shrink-0 opacity-75" />
                            <span className="truncate font-mono">{file.path}</span>
                          </span>
                          <span className="ml-2 shrink-0 text-[11px] text-[#64748B] tabular-nums">
                            {formatBytes(file.size)}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </aside>

        <section className="flex flex-col overflow-hidden rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] lg:col-span-8">
          <div className="flex items-center justify-between border-b border-[#DBEAFE] bg-[#F5F8FF] px-4 py-2.5">
            <span className="truncate font-mono text-xs font-medium text-[#1E293B]">
              desktop_app/{selectedPath}
            </span>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-2.5 py-1 text-xs font-medium text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-[#2563EB]" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <div className="max-h-[480px] overflow-auto p-4">
            {loadingFile ? (
              <p className="text-sm text-[#64748B]">Loading source...</p>
            ) : (
              <pre className="font-mono text-xs leading-relaxed text-[#1E293B]">{content}</pre>
            )}
          </div>
        </section>
      </div>

      <div className="rounded-xl border border-[#DBEAFE] bg-[#FFFFFF] p-5">
        <h2 className="text-sm font-semibold text-[#1E293B]">Sample CSV Templates (UTF-8 with BOM)</h2>
        <p className="mt-1 text-xs text-[#64748B]">
          Generated directly by the Python CSV service for Microsoft Excel and Sinhala Unicode compatibility.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          {TEMPLATES.map((tpl) => (
            <a
              key={tpl.name}
              href={`/api/templates/${tpl.name}`}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-[#DBEAFE] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#1E293B] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
            >
              <Download className="h-3.5 w-3.5 text-[#2563EB]" />
              {tpl.label}
            </a>
          ))}
        </div>
      </div>
    </div>
  );
}
