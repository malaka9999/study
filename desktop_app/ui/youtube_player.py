"""Distraction-free in-app YouTube class recording player (Mobile Data Pack compatible, 2x speed, skip controls)."""

from __future__ import annotations

import html
import http.server
import os
import re
import shutil
import subprocess
import threading
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtWebEngineCore import QWebEngineScript, QWebEngineSettings  # type: ignore
    from PySide6.QtWebEngineWidgets import QWebEngineView  # type: ignore
    WEBENGINE_AVAILABLE = True
except Exception:
    QWebEngineView = None  # type: ignore
    QWebEngineSettings = None  # type: ignore
    QWebEngineScript = None  # type: ignore
    WEBENGINE_AVAILABLE = False

_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

_QUALITY_LABELS: list[tuple[str, str]] = [
    ("Auto", "default"),
    ("240p (Save)", "small"),
    ("360p (Save)", "medium"),
    ("480p", "large"),
    ("720p HD", "hd720"),
]


def extract_youtube_video_id(url: str) -> str | None:
    """Extract the 11-char YouTube video ID from watch, youtu.be, live, shorts, embed URLs, or bare ID."""
    raw = (url or "").strip()
    if not raw:
        return None
    if _YT_ID_RE.match(raw):
        return raw

    if not re.match(r"^[a-zA-Z]+://", raw):
        raw = "https://" + raw
    try:
        parsed = urlparse(raw)
    except Exception:
        return None

    host = (parsed.hostname or "").lower()
    path_parts = [p for p in (parsed.path or "").split("/") if p]
    qs = parse_qs(parsed.query or "")

    if "youtu.be" in host:
        if path_parts and _YT_ID_RE.match(path_parts[0]):
            return path_parts[0]
        return None

    if "youtube.com" in host or "youtube-nocookie.com" in host:
        if "v" in qs and qs["v"] and _YT_ID_RE.match(qs["v"][0]):
            return qs["v"][0]
        if len(path_parts) >= 2 and path_parts[0] in ("embed", "live", "shorts", "v"):
            if _YT_ID_RE.match(path_parts[1]):
                return path_parts[1]
    return None


def build_youtube_focus_injection_script() -> str:
    """Lightweight CSS + MutationObserver injected into youtube.com/watch for smooth Mobile Data Pack focus playback."""
    return r"""
(function() {
  if (window.__alFocusInjected) return;
  window.__alFocusInjected = true;

  var css = `
    ytd-masthead, #masthead-container, #guide, ytd-mini-guide-renderer,
    #secondary, #secondary-inner, #related, #below, #comments, ytd-comments,
    #chat, ytd-live-chat-frame, ytd-merch-shelf-renderer,
    .ytp-endscreen-content, .html5-endscreen, .ytp-ce-element,
    .ytp-pause-overlay, .ytp-videowall-still, .ytp-suggestion-set,
    .ytp-autonav-toggle-button, .ytp-next-button,
    ytd-popup-container, tp-yt-paper-dialog {
      display: none !important;
      visibility: hidden !important;
      pointer-events: none !important;
    }
    html, body, ytd-app, ytd-page-manager, ytd-watch-flexy {
      background: #000000 !important;
      margin: 0 !important;
      padding: 0 !important;
      overflow: hidden !important;
      width: 100vw !important;
      height: 100vh !important;
    }
    #player, #player-container-outer, #player-container-inner,
    #player-container, #ytd-player, #movie_player {
      position: fixed !important;
      inset: 0 !important;
      width: 100vw !important;
      height: 100vh !important;
      max-width: 100vw !important;
      max-height: 100vh !important;
      z-index: 99990 !important;
      background: #000000 !important;
    }
    #al-end-shield {
      display: none;
      position: fixed;
      inset: 0;
      z-index: 99999;
      background: rgba(0, 0, 0, 0.94);
      color: #FAFAFA;
      font-family: "Segoe UI", system-ui, sans-serif;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 12px;
      text-align: center;
    }
    #al-end-shield.visible { display: flex !important; }
    #al-end-shield button {
      background: #2563EB;
      color: #FFFFFF;
      border: 0;
      border-radius: 10px;
      padding: 10px 18px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
    }
  `;

  function ensureStyleAndShield() {
    if (!document.getElementById("al-focus-css") && document.head) {
      var st = document.createElement("style");
      st.id = "al-focus-css";
      st.textContent = css;
      document.head.appendChild(st);
    }
    if (!document.getElementById("al-end-shield") && document.body) {
      var shield = document.createElement("div");
      shield.id = "al-end-shield";
      shield.innerHTML = '<div style="font-size:18px;font-weight:700;">Recording Finished</div>'
        + '<div style="font-size:13px;color:#A1A1AA;">Suggested videos hidden for distraction-free focus.</div>'
        + '<button id="al-replay-btn" type="button">Watch Again</button>';
      document.body.appendChild(shield);
      var btn = document.getElementById("al-replay-btn");
      if (btn) {
        btn.addEventListener("click", function() {
          var v = document.querySelector("video");
          shield.classList.remove("visible");
          if (v) { v.currentTime = 0; v.play(); }
        });
      }
    }
  }

  function disableAutoplayAndAttach() {
    var autoBtn = document.querySelector('.ytp-autonav-toggle-button[aria-checked="true"]');
    if (autoBtn) { try { autoBtn.click(); } catch (e) {} }
    var v = document.querySelector("video");
    if (v && !v.__alHooked) {
      v.__alHooked = true;
      v.addEventListener("ended", function() {
        var s = document.getElementById("al-end-shield");
        if (s) s.classList.add("visible");
      });
      v.addEventListener("play", function() {
        var s = document.getElementById("al-end-shield");
        if (s) s.classList.remove("visible");
      });
    }
  }

  window.__alFocusToggle = function() {
    var v = document.querySelector("video");
    if (!v) return;
    var s = document.getElementById("al-end-shield");
    if (s) s.classList.remove("visible");
    if (v.paused || v.ended) v.play();
    else v.pause();
  };

  window.__alFocusSkip = function(delta) {
    var v = document.querySelector("video");
    if (!v) return;
    var s = document.getElementById("al-end-shield");
    if (s) s.classList.remove("visible");
    var dur = isFinite(v.duration) ? v.duration : (v.currentTime + Math.abs(delta) + 60);
    v.currentTime = Math.max(0, Math.min(dur - 0.5, (v.currentTime || 0) + delta));
  };

  window.__alFocusSpeed = function(rate) {
    var v = document.querySelector("video");
    if (v) v.playbackRate = rate;
  };

  window.__alFocusQuality = function(qKey) {
    var mp = document.getElementById("movie_player");
    if (!mp) return;
    try {
      if (qKey === "default" && mp.setPlaybackQualityRange) {
        mp.setPlaybackQualityRange("tiny", "highres");
      } else if (mp.setPlaybackQualityRange) {
        mp.setPlaybackQualityRange(qKey, qKey);
      } else if (mp.setPlaybackQuality) {
        mp.setPlaybackQuality(qKey);
      }
    } catch (e) {}
  };

  window.__alFocusFullscreen = function() {
    var el = document.getElementById("movie_player") || document.documentElement;
    if (!document.fullscreenElement) {
      if (el && el.requestFullscreen) el.requestFullscreen();
    } else if (document.exitFullscreen) {
      document.exitFullscreen();
    }
  };

  function tick() {
    ensureStyleAndShield();
    disableAutoplayAndAttach();
  }

  tick();
  if (document.documentElement) {
    var obs = new MutationObserver(function() { tick(); });
    obs.observe(document.documentElement, { childList: true, subtree: true });
  }
  setInterval(tick, 2500);
})();
"""


def build_focus_player_html(video_id: str, title: str = "", dark: bool = True) -> str:
    """Build a clean, distraction-free single-video HTML player with 2x speed, skips, Data Saver quality, and endshield."""
    safe_vid = re.sub(r"[^A-Za-z0-9_-]", "", video_id or "")[:11]
    safe_title = html.escape(title or "Class Recording")
    bg = "#000000" if dark else "#0B0F19"
    bar_bg = "#09090B"
    border = "#27272A"
    accent = "#2563EB"
    text = "#FAFAFA"
    muted = "#A1A1AA"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{safe_title}</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; padding: 0; width: 100%; height: 100%;
    background: {bg}; color: {text};
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    overflow: hidden;
    display: flex; flex-direction: column;
  }}
  .stage {{
    position: relative; flex: 1; background: #000000; width: 100%; min-height: 200px;
  }}
  #yt-frame {{
    position: absolute; inset: 0; width: 100%; height: 100%; border: 0;
  }}
  .end-shield {{
    display: none; position: absolute; inset: 0; z-index: 20;
    background: rgba(0, 0, 0, 0.94);
    flex-direction: column; align-items: center; justify-content: center; gap: 12px;
    text-align: center; padding: 24px;
  }}
  .end-shield.visible {{ display: flex; }}
  button {{
    background: #18181B; color: {text}; border: 1px solid {border};
    border-radius: 8px; padding: 8px 14px; font-size: 13px; font-weight: 600; cursor: pointer;
  }}
  button.primary {{ background: {accent}; border-color: {accent}; color: #FFFFFF; }}
</style>
</head>
<body>
  <div class="stage" id="player-stage">
    <div id="yt-frame"></div>
    <div class="end-shield" id="end-shield">
      <div style="font-size:18px;font-weight:700;">Recording Finished</div>
      <div style="font-size:13px;color:{muted};">Suggested videos hidden to keep your focus.</div>
      <button class="primary" onclick="replayVideo()">Watch Again</button>
    </div>
  </div>

<script>
  var ytPlayer = null;

  function onYouTubeIframeAPIReady() {{
    ytPlayer = new YT.Player("yt-frame", {{
      host: "https://www.youtube.com",
      videoId: "{safe_vid}",
      playerVars: {{
        autoplay: 1,
        controls: 1,
        rel: 0,
        modestbranding: 1,
        iv_load_policy: 3,
        playsinline: 1,
        fs: 1,
        origin: window.location.origin
      }},
      events: {{
        onStateChange: function(ev) {{
          var shield = document.getElementById("end-shield");
          if (ev.data === YT.PlayerState.ENDED) shield.classList.add("visible");
          else if (ev.data === YT.PlayerState.PLAYING) shield.classList.remove("visible");
        }}
      }}
    }});
  }}

  window.togglePlay = function() {{
    if (!ytPlayer || !ytPlayer.getPlayerState) return;
    if (ytPlayer.getPlayerState() === YT.PlayerState.PLAYING) ytPlayer.pauseVideo();
    else {{
      document.getElementById("end-shield").classList.remove("visible");
      ytPlayer.playVideo();
    }}
  }};

  window.skipBy = function(delta) {{
    if (!ytPlayer || !ytPlayer.getCurrentTime) return;
    var cur = ytPlayer.getCurrentTime() || 0;
    var total = ytPlayer.getDuration() || 0;
    var target = Math.max(0, total > 0 ? Math.min(total - 1, cur + delta) : cur + delta);
    document.getElementById("end-shield").classList.remove("visible");
    ytPlayer.seekTo(target, true);
  }};

  window.setSpeed = function(rate) {{
    if (ytPlayer && ytPlayer.setPlaybackRate) ytPlayer.setPlaybackRate(rate);
  }};

  window.setQuality = function(q) {{
    if (ytPlayer && ytPlayer.setPlaybackQuality) ytPlayer.setPlaybackQuality(q);
  }};

  window.replayVideo = function() {{
    document.getElementById("end-shield").classList.remove("visible");
    if (ytPlayer) {{ ytPlayer.seekTo(0, true); ytPlayer.playVideo(); }}
  }};

  window.toggleFullscreen = function() {{
    var el = document.getElementById("player-stage");
    if (!document.fullscreenElement) {{
      if (el.requestFullscreen) el.requestFullscreen();
    }} else if (document.exitFullscreen) {{
      document.exitFullscreen();
    }}
  }};

  var tag = document.createElement("script");
  tag.src = "https://www.youtube.com/iframe_api";
  document.head.appendChild(tag);
</script>
</body>
</html>"""


class LocalYouTubePlayerServer:
    """Serves the distraction-free player HTML on http://127.0.0.1:<port> so YouTube embeds cleanly without Error 153."""

    def __init__(self) -> None:
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._port: int = 0

    def start(self) -> int:
        if self._server is not None:
            return self._port

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path != "/player":
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = parse_qs(parsed.query)
                vid = (qs.get("v") or [""])[0]
                title = (qs.get("title") or ["Class Recording"])[0]
                dark = (qs.get("dark") or ["1"])[0] == "1"
                body = build_focus_player_html(vid, title=title, dark=dark).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _format: str, *_args: object) -> None:
                return

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._port = int(self._server.server_address[1])
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self._port

    def url_for(self, video_id: str, title: str = "", dark: bool = True) -> str:
        port = self.start()
        return f"http://127.0.0.1:{port}/player?v={quote(video_id)}&title={quote(title)}&dark={'1' if dark else '0'}"

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self._port = 0


def _launch_app_mode_browser(url: str) -> None:
    """Open URL in a borderless standalone browser app window (zero tabs/address bar/sidebars) when possible."""
    candidates: list[str] = []
    for name in ("msedge", "chrome", "google-chrome", "chromium"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    if os.name == "nt":
        for p in (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ):
            if Path(p).exists() and p not in candidates:
                candidates.append(p)

    for exe in candidates:
        try:
            subprocess.Popen([exe, f"--app={url}", "--window-size=1180,740"])
            return
        except Exception:
            continue
    webbrowser.open(url)


class _FullscreenStageWindow(QWidget):
    """Dedicated frameless fullscreen host window for crisp, tear-free video playback with Esc/F support."""

    exit_requested = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle("A/L Study Manager — Focus Player")
        self.setStyleSheet("background-color: #000000;")
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(0)

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.exit_requested.emit)
        QShortcut(QKeySequence("F"), self, self.exit_requested.emit)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F):
            self.exit_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self.exit_requested.emit()
        event.accept()


class YouTubePlayerWidget(QWidget):
    """Simple, smooth Distraction-Free Class Player with Data Pack support, 2x speed, skips, and true fullscreen."""

    url_loaded = Signal(str)
    playback_closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._server = LocalYouTubePlayerServer()
        self._current_video_id: str | None = None
        self._current_title: str = "Class Recording"
        self._theme: str = "light"
        self._playback_mode: str = "direct"  # "direct" (www.youtube.com Data Pack) | "embed"
        self._web_view = None
        self._speed_buttons: dict[float, QPushButton] = {}
        self._active_speed: float = 1.0
        self._is_fullscreen: bool = False
        self._fs_window: _FullscreenStageWindow | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        self.card = QFrame()
        self.card.setObjectName("card")
        self._card_layout = QVBoxLayout(self.card)
        self._card_layout.setContentsMargins(16, 14, 16, 14)
        self._card_layout.setSpacing(10)

        # Clean compact header
        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        self.hdr_title = QLabel("Class Recording Player")
        self.hdr_title.setObjectName("sectionTitle")
        self.hdr_sub = QLabel("Focus lock (zero suggestions) · YouTube Data Pack ready")
        self.hdr_sub.setObjectName("mutedText")
        hdr.addWidget(self.hdr_title)
        hdr.addWidget(self.hdr_sub, 1)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Direct (Data Pack)", "direct")
        self.mode_combo.addItem("Clean Embed", "embed")
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        hdr.addWidget(self.mode_combo)
        self._card_layout.addLayout(hdr)

        # Clean 1-row URL input bar
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste YouTube video link (youtube.com/watch?v=... or youtu.be/...)")
        self.url_input.returnPressed.connect(self.load_from_input)

        self.play_btn = QPushButton("Play")
        self.play_btn.setObjectName("primaryButton")
        self.play_btn.clicked.connect(self.load_from_input)

        self.popout_btn = QPushButton("Browser Window")
        self.popout_btn.setObjectName("secondaryButton")
        self.popout_btn.setToolTip("Open on m.youtube.com in a minimal standalone window")
        self.popout_btn.clicked.connect(self._open_popout)

        self.clear_btn = QPushButton("Close")
        self.clear_btn.setObjectName("secondaryButton")
        self.clear_btn.clicked.connect(self.clear_video)

        bar.addWidget(self.url_input, 1)
        bar.addWidget(self.play_btn)
        bar.addWidget(self.popout_btn)
        bar.addWidget(self.clear_btn)
        self._card_layout.addLayout(bar)

        # Theater stage containing WebEngineView + single sleek dark transport bar
        self.stage = QFrame()
        self.stage.setStyleSheet(
            "QFrame { background-color: #000000; border-radius: 14px; border: 1px solid #27272A; }"
        )
        self.stage_layout = QVBoxLayout(self.stage)
        self.stage_layout.setContentsMargins(0, 0, 0, 0)
        self.stage_layout.setSpacing(0)
        self.stage.setVisible(False)

        if WEBENGINE_AVAILABLE and QWebEngineView is not None:
            self._web_view = QWebEngineView()
            self._web_view.setMinimumHeight(440)
            if QWebEngineSettings is not None:
                settings = self._web_view.settings()
                settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
                settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
                settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
            if QWebEngineScript is not None:
                script = QWebEngineScript()
                script.setName("ALFocusYouTubeScript")
                script.setSourceCode(build_youtube_focus_injection_script())
                script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
                script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
                script.setRunsOnSubFrames(False)
                self._web_view.page().scripts().insert(script)

            # Hook QtWebEngine HTML5 fullscreen signals directly into native Qt fullscreen!
            self._web_view.page().fullScreenRequested.connect(self._on_web_fullscreen_requested)
            self._web_view.loadFinished.connect(self._on_page_loaded)
            self.stage_layout.addWidget(self._web_view, 1)

            # Sleek dark bottom transport bar inside stage (stays accessible in fullscreen!)
            ctrl_bar = QFrame()
            ctrl_bar.setStyleSheet(
                "QFrame { background-color: #09090B; border-top: 1px solid #27272A; "
                "border-bottom-left-radius: 14px; border-bottom-right-radius: 14px; border-left: none; border-right: none; border-bottom: none; }"
                "QLabel { color: #A1A1AA; background: transparent; }"
            )
            qt_bar = QHBoxLayout(ctrl_bar)
            qt_bar.setContentsMargins(12, 8, 12, 8)
            qt_bar.setSpacing(6)

            for label, fn_name, arg in (
                ("-30s", "skip", "-30"),
                ("-10s", "skip", "-10"),
                ("Play / Pause", "toggle", ""),
                ("+10s", "skip", "10"),
                ("+30s", "skip", "30"),
            ):
                b = QPushButton(label)
                b.setObjectName("primaryButton" if fn_name == "toggle" else "secondaryButton")
                b.clicked.connect(lambda _=False, f=fn_name, a=arg: self._dispatch_control(f, a))
                qt_bar.addWidget(b)

            qt_bar.addStretch(1)
            spd_lbl = QLabel("Speed:")
            qt_bar.addWidget(spd_lbl)

            for rate in (0.75, 1.0, 1.25, 1.5, 2.0):
                b = QPushButton(f"{rate:g}x")
                b.setObjectName("viewPill")
                b.setProperty("active", "true" if rate == 1.0 else "false")
                b.clicked.connect(lambda _=False, r=rate: self._set_speed(r))
                self._speed_buttons[rate] = b
                qt_bar.addWidget(b)

            self.quality_combo = QComboBox()
            for q_label, q_val in _QUALITY_LABELS:
                self.quality_combo.addItem(q_label, q_val)
            self.quality_combo.currentIndexChanged.connect(self._on_quality_changed)
            qt_bar.addWidget(self.quality_combo)

            self.fs_btn = QPushButton("Fullscreen")
            self.fs_btn.setObjectName("primaryButton")
            self.fs_btn.setToolTip("Toggle Fullscreen (F / Esc)")
            self.fs_btn.clicked.connect(self.toggle_fullscreen)
            qt_bar.addWidget(self.fs_btn)

            self.stage_layout.addWidget(ctrl_bar)
        else:
            fallback_box = QVBoxLayout()
            fallback_box.setContentsMargins(18, 18, 18, 18)
            fallback_box.setSpacing(6)
            self.fallback_lbl = QLabel(
                "Playing in standalone Distraction-Free Focus Window (zero suggested videos, 2x speed, YouTube Data Pack ready)."
            )
            self.fallback_lbl.setStyleSheet("color: #FAFAFA;")
            self.fallback_lbl.setWordWrap(True)
            fallback_box.addWidget(self.fallback_lbl)
            self.stage_layout.addLayout(fallback_box)

        self._card_layout.addWidget(self.stage, 1)
        outer.addWidget(self.card)

    def _on_web_fullscreen_requested(self, request) -> None:
        """Handle YouTube HTML5 requestFullscreen/exitFullscreen inside QtWebEngine."""
        try:
            want_fs = bool(request.toggleOn())
            request.accept()
            self._set_fullscreen(want_fs)
        except Exception:
            pass

    def toggle_fullscreen(self) -> None:
        self._set_fullscreen(not self._is_fullscreen)

    def _set_fullscreen(self, enable: bool) -> None:
        if enable == self._is_fullscreen:
            return
        if enable:
            self._is_fullscreen = True
            self._card_layout.removeWidget(self.stage)
            if self._fs_window is None:
                self._fs_window = _FullscreenStageWindow()
                self._fs_window.exit_requested.connect(lambda: self._set_fullscreen(False))
            self._fs_window.layout_box.addWidget(self.stage, 1)
            self.stage.setVisible(True)
            if hasattr(self, "fs_btn"):
                self.fs_btn.setText("Exit Fullscreen")
            self._fs_window.showFullScreen()
            self._fs_window.raise_()
            self._fs_window.activateWindow()
        else:
            self._is_fullscreen = False
            if self._fs_window is not None:
                self._fs_window.layout_box.removeWidget(self.stage)
                self._fs_window.hide()
            self._card_layout.addWidget(self.stage, 1)
            if hasattr(self, "fs_btn"):
                self.fs_btn.setText("Fullscreen")
            if self._playback_mode == "embed" and self._web_view is not None:
                self._web_view.page().runJavaScript(
                    "if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();"
                )

    def _on_mode_changed(self) -> None:
        self._playback_mode = str(self.mode_combo.currentData() or "direct")
        if self._current_video_id and self.stage.isVisible():
            self.load_url(self.url_input.text().strip(), title=self._current_title, auto_open=False)

    def _on_page_loaded(self, _ok: bool) -> None:
        if self._playback_mode == "direct" and self._web_view is not None:
            self._web_view.page().runJavaScript(build_youtube_focus_injection_script())
            if self._active_speed != 1.0:
                self._web_view.page().runJavaScript(f"window.__alFocusSpeed && window.__alFocusSpeed({self._active_speed});")

    def _dispatch_control(self, kind: str, arg: str) -> None:
        if self._web_view is None:
            return
        if self._playback_mode == "direct":
            if kind == "skip":
                js = f"window.__alFocusSkip && window.__alFocusSkip({arg});"
            elif kind == "toggle":
                js = "window.__alFocusToggle && window.__alFocusToggle();"
            elif kind == "speed":
                js = f"window.__alFocusSpeed && window.__alFocusSpeed({arg});"
            elif kind == "quality":
                js = f"window.__alFocusQuality && window.__alFocusQuality('{arg}');"
            elif kind == "fullscreen":
                self.toggle_fullscreen()
                return
            else:
                return
        else:
            if kind == "skip":
                js = f"window.skipBy && window.skipBy({arg});"
            elif kind == "toggle":
                js = "window.togglePlay && window.togglePlay();"
            elif kind == "speed":
                js = f"window.setSpeed && window.setSpeed({arg});"
            elif kind == "quality":
                js = f"window.setQuality && window.setQuality('{arg}');"
            elif kind == "fullscreen":
                self.toggle_fullscreen()
                return
            else:
                return
        self._web_view.page().runJavaScript(js)

    def _set_speed(self, rate: float) -> None:
        self._active_speed = rate
        for r, btn in self._speed_buttons.items():
            btn.setProperty("active", "true" if r == rate else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._dispatch_control("speed", str(rate))

    def _on_quality_changed(self) -> None:
        q_val = str(self.quality_combo.currentData() or "default")
        self._dispatch_control("quality", q_val)

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        if self._current_video_id and self._web_view is not None and self.stage.isVisible() and self._playback_mode == "embed":
            self.load_url(self.url_input.text().strip(), title=self._current_title, auto_open=False)

    def load_from_input(self) -> None:
        self.load_url(self.url_input.text().strip(), title="Class Recording", auto_open=True)

    def load_url(self, url: str, title: str = "Class Recording", auto_open: bool = True) -> bool:
        vid = extract_youtube_video_id(url)
        if not vid:
            QMessageBox.warning(
                self,
                "Invalid YouTube Link",
                "Please paste a valid YouTube link (for example https://www.youtube.com/watch?v=... or https://youtu.be/...).",
            )
            return False

        self.url_input.setText(url)
        self._current_video_id = vid
        self._current_title = title or "Class Recording"

        direct_watch_url = f"https://www.youtube.com/watch?v={vid}"
        embed_player_url = self._server.url_for(vid, title=self._current_title, dark=(self._theme == "dark"))

        self.stage.setVisible(True)
        if self._web_view is not None:
            target = direct_watch_url if self._playback_mode == "direct" else embed_player_url
            self._web_view.load(QUrl(target))
        elif auto_open:
            _launch_app_mode_browser(embed_player_url if self._playback_mode == "embed" else f"https://m.youtube.com/watch?v={vid}")
        self.url_loaded.emit(url)
        return True

    def _open_popout(self) -> None:
        if not self._current_video_id:
            if not self.load_url(self.url_input.text().strip(), title=self._current_title, auto_open=False):
                return
        if self._current_video_id:
            _launch_app_mode_browser(f"https://m.youtube.com/watch?v={self._current_video_id}")

    def clear_video(self) -> None:
        if self._is_fullscreen:
            self._set_fullscreen(False)
        self._current_video_id = None
        if self._web_view is not None:
            self._web_view.setHtml("")
        self.stage.setVisible(False)
        self.playback_closed.emit()

    def shutdown(self) -> None:
        self.clear_video()
        if self._fs_window is not None:
            self._fs_window.close()
            self._fs_window.deleteLater()
            self._fs_window = None
        self._server.stop()
