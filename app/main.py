from pathlib import Path
import threading

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.browser_downloader import (
    browser_download_all,
    check_reddit_session,
    is_browser_download_running,
    is_login_window_open,
    open_reddit_login_window,
    request_stop_browser_download,
)
from app.database import (
    add_log,
    add_target,
    bulk_add_targets,
    clear_logs,
    clear_targets,
    delete_target,
    get_setting,
    init_db,
    list_logs,
    list_targets,
    set_setting,
)
from app.downloader import (
    download_all,
    is_download_running,
    request_stop_gallery_download,
)


app = FastAPI(title="Reddit Archive App")

app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "users": list_targets("user"),
            "subreddits": list_targets("subreddit"),
            "download_dir": get_setting("download_dir", str(Path("downloads").resolve())),
            "allow_nsfw": get_setting("allow_nsfw", "true").lower() == "true",
            "save_metadata": get_setting("save_metadata", "false").lower() == "true",
            "browser_scroll_rounds": get_setting("browser_scroll_rounds", "30"),
            "browser_scroll_pause_ms": get_setting("browser_scroll_pause_ms", "1200"),
            "target_limit_per_run": get_setting("target_limit_per_run", "5"),
            "delay_between_targets_ms": get_setting("delay_between_targets_ms", "2500"),
            "reddit_sort": get_setting("reddit_sort", "best"),
            "reddit_time": get_setting("reddit_time", "all"),
            "is_running": is_download_running(),
            "browser_running": is_browser_download_running(),
            "login_window_open": is_login_window_open(),
        },
    )


@app.post("/settings")
def update_settings(
    download_dir: str = Form(...),
    allow_nsfw: str | None = Form(None),
    save_metadata: str | None = Form(None),
    browser_scroll_rounds: str = Form("30"),
    browser_scroll_pause_ms: str = Form("1200"),
    target_limit_per_run: str = Form("5"),
    delay_between_targets_ms: str = Form("2500"),
    reddit_sort: str = Form("best"),
    reddit_time: str = Form("all"),
):
    set_setting("download_dir", download_dir.strip())
    set_setting("allow_nsfw", "true" if allow_nsfw == "on" else "false")
    set_setting("save_metadata", "true" if save_metadata == "on" else "false")
    set_setting("browser_scroll_rounds", browser_scroll_rounds.strip() or "30")
    set_setting("browser_scroll_pause_ms", browser_scroll_pause_ms.strip() or "1200")
    set_setting("target_limit_per_run", target_limit_per_run.strip() or "5")
    set_setting("delay_between_targets_ms", delay_between_targets_ms.strip() or "2500")
    set_setting("reddit_sort", reddit_sort.strip() or "best")
    set_setting("reddit_time", reddit_time.strip() or "all")
    add_log("INFO", "Einstellungen gespeichert.")
    return RedirectResponse("/", status_code=303)


@app.post("/targets/add")
def create_target(
    target_type: str = Form(...),
    name: str = Form(...),
):
    if target_type not in {"user", "subreddit"}:
        add_log("ERROR", f"Ungültiger Zieltyp: {target_type}")
        return RedirectResponse("/", status_code=303)

    added = add_target(target_type, name)
    if added:
        add_log("INFO", f"{target_type} hinzugefügt: {name}")
    else:
        add_log("WARN", f"{target_type} übersprungen oder bereits vorhanden: {name}")
    return RedirectResponse("/", status_code=303)


@app.post("/targets/import")
async def import_targets(
    target_type: str = Form(...),
    file: UploadFile = File(...),
):
    if target_type not in {"user", "subreddit"}:
        add_log("ERROR", f"Ungültiger Import-Typ: {target_type}")
        return RedirectResponse("/", status_code=303)

    content = await file.read()

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1", errors="replace")

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    added, skipped = bulk_add_targets(target_type, lines)

    add_log("SUCCESS", f"TXT-Import für {target_type}: {added} hinzugefügt, {skipped} übersprungen.")
    return RedirectResponse("/", status_code=303)




@app.post("/targets/clear")
def clear_target_type(target_type: str = Form(...)):
    if target_type not in {"user", "subreddit"}:
        add_log("ERROR", f"Invalid target type during delete: {target_type}")
        return RedirectResponse("/", status_code=303)

    clear_targets(target_type)
    add_log("WARN", f"Alle {target_type}-Einträge wurden gelöscht.")
    return RedirectResponse("/", status_code=303)


@app.get("/targets/export/{target_type}")
def export_target_type(target_type: str):
    if target_type not in {"user", "subreddit"}:
        return PlainTextResponse("Ungültiger Zieltyp", status_code=400)

    from app.database import export_targets
    content = export_targets(target_type)

    return PlainTextResponse(
        content,
        headers={
            "Content-Disposition": f'attachment; filename="{target_type}.txt"'
        }
    )

@app.post("/targets/delete")
def remove_target(target_id: int = Form(...)):
    delete_target(target_id)
    add_log("INFO", f"Eintrag gelöscht: ID {target_id}")
    return RedirectResponse("/", status_code=303)


@app.post("/download/start")
def start_gallery_download():
    if is_download_running():
        add_log("WARN", "gallery-dl Download läuft bereits.")
        return RedirectResponse("/", status_code=303)

    thread = threading.Thread(target=download_all, daemon=True)
    thread.start()
    return RedirectResponse("/", status_code=303)


@app.post("/download/stop")
def stop_gallery_download():
    request_stop_gallery_download()
    return RedirectResponse("/", status_code=303)


@app.post("/download/browser/start")
def start_browser_download():
    if is_browser_download_running():
        add_log("WARN", "Browser download is already running.")
        return RedirectResponse("/", status_code=303)

    thread = threading.Thread(target=browser_download_all, daemon=True)
    thread.start()
    return RedirectResponse("/", status_code=303)


@app.post("/download/browser/stop")
def stop_browser_download():
    request_stop_browser_download()
    return RedirectResponse("/", status_code=303)


@app.post("/browser/login")
def open_browser_login():
    thread = threading.Thread(target=open_reddit_login_window, daemon=True)
    thread.start()
    add_log("INFO", "Opening browser login.")
    return RedirectResponse("/", status_code=303)


@app.post("/browser/session-check")
def run_session_check():
    thread = threading.Thread(target=check_reddit_session, daemon=True)
    thread.start()
    add_log("INFO", "Starting session check.")
    return RedirectResponse("/", status_code=303)


@app.post("/logs/clear")
def clear_log_entries():
    clear_logs()
    return RedirectResponse("/", status_code=303)


@app.get("/api/logs")
def api_logs():
    return JSONResponse(
        {
            "running": is_download_running(),
            "browser_running": is_browser_download_running(),
            "login_window_open": is_login_window_open(),
            "logs": list_logs(250),
        }
    )


@app.get("/api/status")
def api_status():
    return JSONResponse(
        {
            "running": is_download_running(),
            "browser_running": is_browser_download_running(),
            "login_window_open": is_login_window_open(),
        }
    )
