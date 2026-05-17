import re
import subprocess
import threading
from pathlib import Path

from app.database import add_log, get_setting, list_targets
from app.reddit_url import build_reddit_url


_download_lock = threading.Lock()
_is_running = False
_stop_requested = False
_current_process: subprocess.Popen | None = None

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")


def clean_terminal_text(value: str) -> str:
    return ANSI_ESCAPE.sub("", value).strip()


def is_download_running() -> bool:
    return _is_running


def request_stop_gallery_download() -> None:
    global _stop_requested, _current_process
    _stop_requested = True
    add_log("WARN", "Stop für gallery-dl wurde angefordert.")

    if _current_process and _current_process.poll() is None:
        try:
            _current_process.terminate()
            add_log("WARN", "gallery-dl Prozess wurde beendet.")
        except Exception as error:
            add_log("ERROR", f"gallery-dl konnte nicht beendet werden: {error}")


def run_gallery_dl(url: str, output_dir: Path, allow_nsfw: bool, save_metadata: bool) -> int:
    global _current_process

    output_dir.mkdir(parents=True, exist_ok=True)

    command = [
        "gallery-dl",
        "--directory",
        str(output_dir),
        "--no-part",
        url,
    ]

    if save_metadata:
        command.insert(-1, "--write-metadata")
        command.insert(-1, "--write-info-json")

    if allow_nsfw:
        command.insert(1, "--filter")
        command.insert(2, "True")

    add_log("INFO", f"Starte gallery-dl Download: {url}")

    _current_process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    assert _current_process.stdout is not None

    for line in _current_process.stdout:
        if _stop_requested:
            request_stop_gallery_download()
            break

        clean_line = clean_terminal_text(line)
        if clean_line:
            add_log("INFO", clean_line)

    return_code = _current_process.wait()
    _current_process = None

    if _stop_requested:
        add_log("WARN", f"gallery-dl gestoppt: {url}")
    elif return_code == 0:
        add_log("SUCCESS", f"Fertig: {url}")
    else:
        add_log("ERROR", f"Download fehlgeschlagen ({return_code}): {url}")

    return return_code


def download_all() -> None:
    global _is_running, _stop_requested

    if not _download_lock.acquire(blocking=False):
        add_log("WARN", "Es läuft bereits ein gallery-dl Download.")
        return

    _is_running = True
    _stop_requested = False

    try:
        base_dir = Path(get_setting("download_dir", str(Path("downloads").resolve())))
        allow_nsfw = get_setting("allow_nsfw", "true").lower() == "true"
        save_metadata = get_setting("save_metadata", "false").lower() == "true"
        reddit_sort = get_setting("reddit_sort", "best")
        reddit_time = get_setting("reddit_time", "all")

        users = list_targets("user")
        subreddits = list_targets("subreddit")

        if not users and not subreddits:
            add_log("WARN", "No users or subreddits added.")
            return

        add_log("INFO", f"Sorting: {reddit_sort}, Time range: {reddit_time}, Metadata: {save_metadata}")

        for user in users:
            if _stop_requested:
                break

            url = build_reddit_url("user", user["name"], reddit_sort, reddit_time)
            target_dir = base_dir / "users" / user["name"]
            run_gallery_dl(url, target_dir, allow_nsfw, save_metadata)

        for subreddit in subreddits:
            if _stop_requested:
                break

            url = build_reddit_url("subreddit", subreddit["name"], reddit_sort, reddit_time)
            target_dir = base_dir / "subreddits" / subreddit["name"]
            run_gallery_dl(url, target_dir, allow_nsfw, save_metadata)

    finally:
        _is_running = False
        _stop_requested = False
        _download_lock.release()
