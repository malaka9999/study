import express from 'express';
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
import {createServer as createViteServer} from 'vite';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DESKTOP_ROOT = path.resolve(__dirname, 'desktop_app');
const DIST_ROOT = path.resolve(__dirname, 'dist');
const PORT = Number(process.env.PORT) || 3000;

interface DesktopFileEntry {
  path: string;
  size: number;
  category: string;
}

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let j = 0; j < 8; j++) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[i] = c >>> 0;
  }
  return table;
})();

function crc32(buffer: Buffer): number {
  let crc = 0xffffffff;
  for (let i = 0; i < buffer.length; i++) {
    crc = CRC_TABLE[(crc ^ buffer[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function buildZipBuffer(entries: Array<{name: string; data: Buffer}>): Buffer {
  const localParts: Buffer[] = [];
  const centralParts: Buffer[] = [];
  let offset = 0;

  for (const entry of entries) {
    const nameBuf = Buffer.from(entry.name.replace(/\\/g, '/'), 'utf8');
    const data = entry.data;
    const checksum = crc32(data);

    const localHeader = Buffer.alloc(30);
    localHeader.writeUInt32LE(0x04034b50, 0); // Local file header signature
    localHeader.writeUInt16LE(20, 4); // Version needed
    localHeader.writeUInt16LE(0x0800, 6); // UTF-8 filename flag
    localHeader.writeUInt16LE(0, 8); // Compression: STORE
    localHeader.writeUInt16LE(0, 10); // Mod time
    localHeader.writeUInt16LE(0, 12); // Mod date
    localHeader.writeUInt32LE(checksum, 14);
    localHeader.writeUInt32LE(data.length, 18);
    localHeader.writeUInt32LE(data.length, 22);
    localHeader.writeUInt16LE(nameBuf.length, 26);
    localHeader.writeUInt16LE(0, 28); // Extra length

    localParts.push(localHeader, nameBuf, data);

    const centralHeader = Buffer.alloc(46);
    centralHeader.writeUInt32LE(0x02014b50, 0); // Central directory signature
    centralHeader.writeUInt16LE(20, 4); // Version made by
    centralHeader.writeUInt16LE(20, 6); // Version needed
    centralHeader.writeUInt16LE(0x0800, 8); // UTF-8 flag
    centralHeader.writeUInt16LE(0, 10); // Compression: STORE
    centralHeader.writeUInt16LE(0, 12);
    centralHeader.writeUInt16LE(0, 14);
    centralHeader.writeUInt32LE(checksum, 16);
    centralHeader.writeUInt32LE(data.length, 20);
    centralHeader.writeUInt32LE(data.length, 24);
    centralHeader.writeUInt16LE(nameBuf.length, 28);
    centralHeader.writeUInt16LE(0, 30);
    centralHeader.writeUInt16LE(0, 32);
    centralHeader.writeUInt16LE(0, 34);
    centralHeader.writeUInt16LE(0, 36);
    centralHeader.writeUInt32LE(0, 38);
    centralHeader.writeUInt32LE(offset, 42);

    centralParts.push(centralHeader, nameBuf);
    offset += localHeader.length + nameBuf.length + data.length;
  }

  const centralDir = Buffer.concat(centralParts);
  const endRecord = Buffer.alloc(22);
  endRecord.writeUInt32LE(0x06054b50, 0);
  endRecord.writeUInt16LE(0, 4);
  endRecord.writeUInt16LE(0, 6);
  endRecord.writeUInt16LE(entries.length, 8);
  endRecord.writeUInt16LE(entries.length, 10);
  endRecord.writeUInt32LE(centralDir.length, 12);
  endRecord.writeUInt32LE(offset, 16);
  endRecord.writeUInt16LE(0, 20);

  return Buffer.concat([...localParts, centralDir, endRecord]);
}

function classifyFile(relPath: string): string {
  if (relPath.startsWith('database/')) return 'Database';
  if (relPath.startsWith('services/')) return 'Services';
  if (relPath.startsWith('ui/')) return 'PySide6 UI';
  if (relPath.startsWith('i18n/')) return 'Localization';
  if (relPath.startsWith('templates/')) return 'CSV Templates';
  if (relPath.startsWith('assets/')) return 'Icons & Assets';
  if (relPath.startsWith('installer/')) return 'Windows Installer';
  if (relPath.startsWith('.github/')) return 'CI / GitHub Actions';
  if (relPath.startsWith('tests/')) return 'Tests';
  return 'Root & Packaging';
}

function collectDesktopFiles(dir: string, base: string = dir): DesktopFileEntry[] {
  const results: DesktopFileEntry[] = [];
  if (!fs.existsSync(dir)) return results;

  const items = fs.readdirSync(dir, {withFileTypes: true});
  for (const item of items) {
    if (
      item.name === '__pycache__' ||
      item.name === 'data' ||
      item.name === 'backups' ||
      item.name === 'google' ||
      item.name === 'token.json' ||
      item.name === 'credentials.json' ||
      item.name.endsWith('.pyc') ||
      item.name.endsWith('.db') ||
      item.name.endsWith('.sqlite') ||
      item.name.endsWith('.sqlite3')
    ) {
      continue;
    }
    const fullPath = path.join(dir, item.name);
    if (item.isDirectory()) {
      results.push(...collectDesktopFiles(fullPath, base));
    } else if (item.isFile()) {
      const rel = path.relative(base, fullPath).replace(/\\/g, '/');
      const stat = fs.statSync(fullPath);
      results.push({
        path: rel,
        size: stat.size,
        category: classifyFile(rel),
      });
    }
  }
  return results.sort((a, b) => a.path.localeCompare(b.path));
}

function safeResolveDesktopPath(relPath: string): string | null {
  if (!relPath || relPath.includes('\0')) return null;
  const normalized = path.normalize(relPath).replace(/^(\.\.(\/|\\|$))+/, '');
  const resolved = path.resolve(DESKTOP_ROOT, normalized);
  if (!resolved.startsWith(DESKTOP_ROOT + path.sep)) {
    return null;
  }
  return resolved;
}

async function startServer() {
  const app = express();

  app.get('/api/desktop-files', (_req, res) => {
    try {
      const files = collectDesktopFiles(DESKTOP_ROOT);
      res.json({files});
    } catch (err) {
      res.status(500).json({error: err instanceof Error ? err.message : 'Failed to list files'});
    }
  });

  app.get('/api/desktop-file', (req, res) => {
    const relPath = typeof req.query.path === 'string' ? req.query.path : '';
    const fullPath = safeResolveDesktopPath(relPath);
    if (!fullPath || !fs.existsSync(fullPath) || !fs.statSync(fullPath).isFile()) {
      res.status(404).json({error: 'File not found'});
      return;
    }
    try {
      const lower = relPath.toLowerCase();
      if (lower.endsWith('.ico') || lower.endsWith('.png')) {
        const stat = fs.statSync(fullPath);
        res.json({
          path: relPath,
          content: `[Binary asset: ${relPath} (${stat.size} bytes) — included automatically inside the downloaded ZIP and PyInstaller EXE bundle.]`,
        });
        return;
      }
      const content = fs.readFileSync(fullPath, 'utf8');
      res.json({path: relPath, content});
    } catch (err) {
      res.status(500).json({error: err instanceof Error ? err.message : 'Failed to read file'});
    }
  });

  app.get('/api/templates/:name', (req, res) => {
    const allowed = new Set([
      'daily_tasks_template.csv',
      'online_classes_template.csv',
      'past_papers_template.csv',
      'teacher_papers_template.csv',
      'study_timetable_template.csv',
    ]);
    const name = req.params.name;
    if (!allowed.has(name)) {
      res.status(404).json({error: 'Template not found'});
      return;
    }
    const fullPath = path.join(DESKTOP_ROOT, 'templates', name);
    if (!fs.existsSync(fullPath)) {
      res.status(404).json({error: 'Template file missing'});
      return;
    }
    res.setHeader('Content-Type', 'text/csv; charset=utf-8');
    res.setHeader('Content-Disposition', `attachment; filename="${name}"`);
    res.send(fs.readFileSync(fullPath));
  });

  app.get('/api/download-zip', (_req, res) => {
    try {
      const files = collectDesktopFiles(DESKTOP_ROOT);
      const entries = files.map((file) => ({
        name: `ALStudyManager/${file.path}`,
        data: fs.readFileSync(path.join(DESKTOP_ROOT, file.path)),
      }));
      const zipBuffer = buildZipBuffer(entries);
      res.setHeader('Content-Type', 'application/zip');
      res.setHeader('Content-Disposition', 'attachment; filename="AL-Study-Manager-Windows-Source.zip"');
      res.setHeader('Content-Length', String(zipBuffer.length));
      res.send(zipBuffer);
    } catch (err) {
      res.status(500).json({error: err instanceof Error ? err.message : 'Failed to build ZIP archive'});
    }
  });

  if (process.env.NODE_ENV === 'production' && fs.existsSync(DIST_ROOT)) {
    app.use(express.static(DIST_ROOT));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(DIST_ROOT, 'index.html'));
    });
  } else {
    const vite = await createViteServer({
      server: {middlewareMode: true},
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`A/L Study Manager host listening on http://localhost:${PORT}`);
  });
}

startServer();
