import asyncio
import os
import time
import urllib.request
import urllib.error


def _get_url(url: str):
    """Sync helper: fetch URL, return (status_code, content) or (0, None) on error."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8", errors="replace")
            return resp.status, content
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return 0, None


async def cached_fetch(filename: str, url: str, max_age_seconds: int = 3600) -> str:
    """
    If the file at `filename` is older than `max_age_seconds`, refresh it from `url`.
    On successful 200 response, overwrite the file and return the new content.
    Otherwise (file is fresh, or HTTP error), return the current file content.
    """
    needs_refresh = True
    try:
        mtime = os.path.getmtime(filename)
        if time.time() - mtime < max_age_seconds:
            needs_refresh = False
    except FileNotFoundError:
        pass

    if needs_refresh:
        status, content = await asyncio.to_thread(_get_url, url)
        if status == 200 and content is not None:
            def _write():
                with open(filename, "w", encoding="utf-8") as f:
                    f.write(content)
            await asyncio.to_thread(_write)
            return content

    # Return existing file content
    try:
        def _read():
            with open(filename, "r", encoding="utf-8") as f:
                return f.read()
        return await asyncio.to_thread(_read)
    except FileNotFoundError:
        return ""
