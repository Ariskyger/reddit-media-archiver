import hashlib
import mimetypes
import subprocess
import threading
from pathlib import Path
from urllib.parse import urlparse

import requests
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError, Error as PlaywrightError

from app.database import add_log, get_setting, list_targets
from app.reddit_url import build_reddit_url


_browser_lock = threading.Lock()
_browser_running = False
_browser_stop_requested = False
_browser_context = None
_current_ytdlp_process: subprocess.Popen | None = None
_login_window_open = False
_login_lock = threading.Lock()

PROFILE_DIR = Path("browser-profile").resolve()

MEDIA_EXTENSIONS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".mp4",
    ".webm",
    ".mov",
    ".m4v",
)

MEDIA_HOST_HINTS = (
    "i.redd.it",
    "preview.redd.it",
    "external-preview.redd.it",
    "v.redd.it",
    "redgifs.com",
    "gfycat.com",
    "imgur.com",
)


def is_browser_download_running() -> bool:
    return _browser_running


def is_login_window_open() -> bool:
    return _login_window_open


def request_stop_browser_download() -> None:
    global _browser_stop_requested, _browser_context, _current_ytdlp_process

    _browser_stop_requested = True
    add_log("WARN", "Stop für Browser-Modus wurde angefordert.")

    if _current_ytdlp_process and _current_ytdlp_process.poll() is None:
        try:
            _current_ytdlp_process.terminate()
            add_log("WARN", "yt-dlp Prozess wurde beendet.")
        except Exception as error:
            add_log("ERROR", f"yt-dlp konnte nicht beendet werden: {error}")

    if _browser_context is not None:
        try:
            _browser_context.close()
            add_log("WARN", "Browser-Kontext wurde geschlossen.")
        except Exception:
            pass


def safe_name(value: str) -> str:
    return "".join(char for char in value if char.isalnum() or char in ("-", "_", ".")).strip() or "file"


def normalize_url(url: str) -> str:
    if not url:
        return ""

    if url.startswith("//"):
        url = "https:" + url

    return url.replace("&amp;", "&")


def looks_like_media(url: str) -> bool:
    url = normalize_url(url)

    if not url.startswith("http"):
        return False

    parsed = urlparse(url)
    lowered = url.lower().split("?")[0]

    if lowered.endswith(MEDIA_EXTENSIONS):
        return True

    return any(host in parsed.netloc for host in MEDIA_HOST_HINTS)


def extract_media_urls(page) -> list[str]:
    urls = page.evaluate(
        """
        () => {
            const found = new Set();

            for (const img of document.querySelectorAll("img")) {
                if (img.src) found.add(img.src);
                if (img.getAttribute("data-lazy-src")) found.add(img.getAttribute("data-lazy-src"));
            }

            for (const video of document.querySelectorAll("video")) {
                if (video.src) found.add(video.src);
                if (video.poster) found.add(video.poster);
                for (const source of video.querySelectorAll("source")) {
                    if (source.src) found.add(source.src);
                }
            }

            for (const source of document.querySelectorAll("source")) {
                if (source.src) found.add(source.src);
                if (source.srcset) {
                    for (const part of source.srcset.split(",")) {
                        const url = part.trim().split(" ")[0];
                        if (url) found.add(url);
                    }
                }
            }

            for (const link of document.querySelectorAll("a")) {
                if (link.href) found.add(link.href);
            }

            return Array.from(found);
        }
        """
    )

    cleaned = []

    for url in urls:
        normalized = normalize_url(url)
        if looks_like_media(normalized):
            cleaned.append(normalized)

    return sorted(set(cleaned))


def guess_filename(url: str, fallback_prefix: str) -> str:
    parsed = urlparse(url)
    path = parsed.path
    name = Path(path).name

    if not name or "." not in name:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
        name = f"{fallback_prefix}-{digest}"

    name = safe_name(name.split("?")[0])

    if "." not in name:
        name += ".bin"

    return name


def download_direct_file(url: str, target_dir: Path, fallback_prefix: str) -> bool:
    if _browser_stop_requested:
        return False

    target_dir.mkdir(parents=True, exist_ok=True)
    filename = guess_filename(url, fallback_prefix)
    target = target_dir / filename

    if target.exists() and target.stat().st_size > 0:
        add_log("INFO", f"Schon vorhanden: {target.name}")
        return True

    headers = {
        "User-Agent": "Mozilla/5.0 RedditArchiveApp/4.0",
        "Referer": "https://www.reddit.com/",
    }

    try:
        with requests.get(url, headers=headers, stream=True, timeout=45) as response:
            if response.status_code >= 400:
                add_log("WARN", f"Direktdownload nicht möglich ({response.status_code}): {url}")
                return False

            content_type = response.headers.get("content-type", "")
            if target.suffix == ".bin":
                guessed_ext = mimetypes.guess_extension(content_type.split(";")[0].strip())
                if guessed_ext:
                    target = target.with_suffix(guessed_ext)

            with target.open("wb") as file:
                for chunk in response.iter_content(chunk_size=1024 * 256):
                    if _browser_stop_requested:
                        add_log("WARN", "Direktdownload gestoppt.")
                        return False
                    if chunk:
                        file.write(chunk)

        add_log("SUCCESS", f"Gespeichert: {target.name}")
        return True

    except Exception as error:
        add_log("ERROR", f"Downloadfehler: {url} | {error}")
        return False


def download_with_ytdlp(url: str, target_dir: Path) -> bool:
    global _current_ytdlp_process

    if _browser_stop_requested:
        return False

    target_dir.mkdir(parents=True, exist_ok=True)

    command = [
        "yt-dlp",
        "--no-playlist",
        "--ignore-errors",
        "--restrict-filenames",
        "-o",
        str(target_dir / "%(title).120s-%(id)s.%(ext)s"),
        url,
    ]

    add_log("INFO", f"yt-dlp versucht: {url}")

    _current_ytdlp_process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    assert _current_ytdlp_process.stdout is not None

    for line in _current_ytdlp_process.stdout:
        if _browser_stop_requested:
            request_stop_browser_download()
            break

        clean = line.strip()
        if clean:
            add_log("INFO", clean)

    return_code = _current_ytdlp_process.wait()
    _current_ytdlp_process = None

    if _browser_stop_requested:
        add_log("WARN", f"yt-dlp gestoppt: {url}")
        return False

    if return_code == 0:
        add_log("SUCCESS", f"yt-dlp fertig: {url}")
        return True

    add_log("WARN", f"yt-dlp konnte nicht laden ({return_code}): {url}")
    return False



def detect_page_problem(page) -> str:
    try:
        title = (page.title() or "").lower()
    except Exception:
        title = ""

    try:
        body_text = page.locator("body").inner_text(timeout=3000).lower()
    except Exception:
        body_text = ""

    not_found_markers = [
        "seite nicht gefunden",
        "page not found",
        "sorry, nobody on reddit goes by that name",
        "there doesn't seem to be anything here",
        "this community doesn't exist",
    ]

    private_markers = [
        "private community",
        "diese community ist privat",
        "you must be invited",
        "moderators have set this community as private",
    ]

    nsfw_markers = [
        "nsfw",
        "over 18",
        "bist du über 18",
        "are you over 18",
    ]

    if any(marker in body_text for marker in not_found_markers) or "not found" in title:
        return "not_found"

    if any(marker in body_text for marker in private_markers):
        return "private"

    if any(marker in body_text for marker in nsfw_markers) and "log in" in body_text:
        return "nsfw_login_required"

    return ""


def open_reddit_login_window() -> None:
    global _login_window_open

    if not _login_lock.acquire(blocking=False):
        add_log("WARN", "Login window is already open. Please close it first.")
        return

    _login_window_open = True
    browser = None

    try:
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR),
                headless=False,
                viewport={"width": 1400, "height": 950},
            )
            page = browser.new_page()
            page.goto("https://www.reddit.com/login/", wait_until="domcontentloaded")
            add_log("INFO", "Reddit login window opened. Please sign in and then close the window.")

            try:
                page.wait_for_timeout(180_000)
            except PlaywrightError as error:
                if "closed" in str(error).lower():
                    add_log("SUCCESS", "Login window closed. Session can now be used.")
                else:
                    raise

    except PlaywrightError as error:
        if "closed" in str(error).lower():
            add_log("SUCCESS", "Login window closed. Session can now be used.")
        else:
            add_log("ERROR", f"Could not open login browser: {type(error).__name__}: {repr(error)}")

    except NotImplementedError as error:
        add_log("ERROR", f"Playwright could not start a browser process. Check whether run.bat is running without --reload. Details: {repr(error)}")

    except Exception as error:
        add_log("ERROR", f"Could not open login browser: {type(error).__name__}: {repr(error)}")

    finally:
        try:
            if browser is not None:
                browser.close()
        except Exception:
            pass

        _login_window_open = False
        _login_lock.release()
        add_log("INFO", "Browser mode is available again.")

def process_target(page, target_type: str, name: str, base_dir: Path, scroll_rounds: int, pause_ms: int, reddit_sort: str, reddit_time: str) -> None:
    if _browser_stop_requested:
        return

    url = build_reddit_url(target_type, name, reddit_sort, reddit_time)
    target_dir = base_dir / ("users" if target_type == "user" else "subreddits") / name

    add_log("INFO", f"Browser opening: {url}")

    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
    except PlaywrightTimeoutError:
        add_log("WARN", f"Timeout beim Öffnen, mache weiter: {url}")
    except Exception as error:
        if _browser_stop_requested:
            add_log("WARN", "Browser-Modus gestoppt.")
            return
        add_log("ERROR", f"Fehler beim Öffnen: {url} | {type(error).__name__}: {repr(error)}")
        return

    page_problem = detect_page_problem(page)
    if page_problem == "not_found":
        add_log("WARN", f"Target not found, skipping: {target_type}/{name}")
        return

    if page_problem == "private":
        add_log("WARN", f"Target is private/inaccessible, skipping: {target_type}/{name}")
        return

    if page_problem == "nsfw_login_required":
        add_log("WARN", f"NSFW/login warning detected. Check whether you are logged into the browser profile: {target_type}/{name}")

    seen: set[str] = set()

    zero_rounds = 0

    for round_number in range(1, scroll_rounds + 1):
        if _browser_stop_requested:
            add_log("WARN", f"Browser-Modus bei {name} gestoppt.")
            break

        try:
            media_urls = extract_media_urls(page)
        except Exception as error:
            if _browser_stop_requested:
                break
            add_log("ERROR", f"Medien konnten nicht extrahiert werden: {type(error).__name__}: {repr(error)}")
            break

        new_urls = [media_url for media_url in media_urls if media_url not in seen]

        add_log("INFO", f"{name}: Scrollrunde {round_number}/{scroll_rounds}, neue Medienlinks: {len(new_urls)}")

        if not new_urls:
            zero_rounds += 1
        else:
            zero_rounds = 0

        if zero_rounds >= 8:
            add_log("WARN", f"{name}: 8 scroll rounds without new media. Skipping target.")
            break

        for media_url in new_urls:
            if _browser_stop_requested:
                break

            seen.add(media_url)

            if "v.redd.it" in media_url or "redgifs.com" in media_url or "gfycat.com" in media_url:
                download_with_ytdlp(media_url, target_dir)
            else:
                if not download_direct_file(media_url, target_dir, name):
                    download_with_ytdlp(media_url, target_dir)

        try:
            page.mouse.wheel(0, 2600)
            page.wait_for_timeout(pause_ms)
        except Exception:
            if _browser_stop_requested:
                break

    if not _browser_stop_requested:
        add_log("SUCCESS", f"Browser-Modus fertig für {target_type}/{name}. Erkannte Medienlinks gesamt: {len(seen)}")


def check_reddit_session() -> None:
    if _login_window_open:
        add_log("WARN", "Session check not possible: login window is still open.")
        return

    try:
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR),
                headless=False,
                viewport={"width": 1200, "height": 800},
            )
            page = browser.new_page()
            page.goto("https://www.reddit.com/", wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(2500)

            body = ""
            try:
                body = page.locator("body").inner_text(timeout=5000).lower()
            except Exception:
                pass

            if "log in" in body or "einloggen" in body or "anmelden" in body:
                add_log("WARN", "Session check: probably not logged in or Reddit is still showing login elements.")
            else:
                add_log("SUCCESS", "Session check completed. If Reddit shows your account in the top-right corner, the session is ready.")

            browser.close()

    except Exception as error:
        add_log("ERROR", f"Session-Check fehlgeschlagen: {type(error).__name__}: {repr(error)}")

def browser_download_all() -> None:
    global _browser_running, _browser_stop_requested, _browser_context

    if _login_window_open:
        add_log("WARN", "Login-Fenster ist noch offen. Bitte erst schließen und dann Browser-Modus starten.")
        return

    if not _browser_lock.acquire(blocking=False):
        add_log("WARN", "Browser download is already running.")
        return

    _browser_running = True
    _browser_stop_requested = False

    try:
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)

        base_dir = Path(get_setting("download_dir", str(Path("downloads").resolve())))
        scroll_rounds = int(get_setting("browser_scroll_rounds", "30"))
        pause_ms = int(get_setting("browser_scroll_pause_ms", "1200"))
        target_limit = int(get_setting("target_limit_per_run", "5"))
        delay_between_targets_ms = int(get_setting("delay_between_targets_ms", "2500"))
        reddit_sort = get_setting("reddit_sort", "best")
        reddit_time = get_setting("reddit_time", "all")

        users = list_targets("user")
        subreddits = list_targets("subreddit")

        all_targets = [("user", item) for item in users] + [("subreddit", item) for item in subreddits]
        if target_limit > 0:
            all_targets = all_targets[:target_limit]

        if not users and not subreddits:
            add_log("WARN", "No users or subreddits added.")
            return

        add_log("INFO", f"Browser-Modus Sorting: {reddit_sort}, Time range: {reddit_time}, Ziele in diesem Durchlauf: {len(all_targets)}")

        with sync_playwright() as playwright:
            add_log("INFO", f"Browser-Profil: {PROFILE_DIR}")
            _browser_context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR),
                headless=False,
                viewport={"width": 1400, "height": 950},
            )
            page = _browser_context.new_page()

            for target_type, target in all_targets:
                if _browser_stop_requested:
                    break

                try:
                    process_target(page, target_type, target["name"], base_dir, scroll_rounds, pause_ms, reddit_sort, reddit_time)
                except Exception as target_error:
                    add_log("ERROR", f"Ziel übersprungen: {target_type}/{target['name']} | {type(target_error).__name__}: {repr(target_error)}")

                if delay_between_targets_ms > 0 and not _browser_stop_requested:
                    add_log("INFO", f"Pause between targets: {delay_between_targets_ms} ms")
                    page.wait_for_timeout(delay_between_targets_ms)

            try:
                _browser_context.close()
            except Exception:
                pass

            _browser_context = None

    except Exception as error:
        if _browser_stop_requested:
            add_log("WARN", "Browser-Download wurde gestoppt.")
        else:
            add_log("ERROR", f"Browser download aborted: {type(error).__name__}: {repr(error)}")

    finally:
        _browser_context = None
        _browser_running = False
        _browser_stop_requested = False
        _browser_lock.release()
