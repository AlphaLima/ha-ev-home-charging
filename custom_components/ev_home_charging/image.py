"""Hochgeladenes Fahrzeugbild: verkleinert speichern und (angemeldet) ausliefern."""
from __future__ import annotations

import io
from pathlib import Path
import re
import uuid

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import CONF_CAR_IMAGE_FILE, DOMAIN

NAME_RE = re.compile(r"[0-9a-f]{32}\.(jpg|png)")


def _folder(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(DOMAIN, "images"))


def save_image(data: bytes, folder: Path, max_side: int = 800) -> str:
    """Bild verkleinern und speichern (PNG mit Transparenz bleibt PNG). Läuft im Executor."""
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    img.thumbnail((max_side, max_side))
    alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{'png' if alpha else 'jpg'}"
    if alpha:
        img.convert("RGBA").save(folder / name, "PNG", optimize=True)
    else:
        img.convert("RGB").save(folder / name, "JPEG", quality=88)
    return name


async def process_image(hass: HomeAssistant, user_input: dict, old_file: str | None) -> dict:
    """Upload-Feld auswerten: neues Bild speichern (altes löschen) bzw. entfernen. Gibt die bereinigte Eingabe zurück."""
    from homeassistant.components.file_upload import process_uploaded_file

    data = dict(user_input)
    file_id = data.pop("image_upload", None)
    remove = bool(data.pop("image_remove", False))
    folder = _folder(hass)

    def _drop(name: str | None) -> None:
        if name and NAME_RE.fullmatch(name):
            (folder / name).unlink(missing_ok=True)

    if file_id:
        def _store() -> str:
            with process_uploaded_file(hass, file_id) as path:
                return save_image(Path(path).read_bytes(), folder)

        data[CONF_CAR_IMAGE_FILE] = await hass.async_add_executor_job(_store)
        await hass.async_add_executor_job(_drop, old_file)
    elif remove:
        await hass.async_add_executor_job(_drop, old_file)
        data.pop(CONF_CAR_IMAGE_FILE, None)
    elif old_file:
        data[CONF_CAR_IMAGE_FILE] = old_file
    return data


class CarImageView(HomeAssistantView):
    url = "/api/ev_home_charging/car_image/{name}"
    name = "api:ev_home_charging:car_image"
    requires_auth = True

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        hass = request.app["hass"]
        if not NAME_RE.fullmatch(name):
            return web.Response(status=404)
        path = _folder(hass) / name
        if not await hass.async_add_executor_job(path.is_file):
            return web.Response(status=404)
        return web.FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})
