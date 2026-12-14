"""Read the native departure selector in foreground mode from the visible Mekong panel."""
import asyncio
from PIL import Image
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import Buffer


def read_selector(frame):
    height, width = frame.shape[:2]
    left, top = int(width * 0.55), int(height * 0.65)
    crop = Image.fromarray(frame[top:int(height * 0.86), left:int(width * 0.86)]).convert("L")
    scale = 2 * 1620 / width
    crop = crop.resize((round(crop.width * scale), round(crop.height * scale)), Image.Resampling.BILINEAR)
    data = Buffer(crop.width * crop.height)
    data.length = data.capacity
    memoryview(data)[:] = crop.tobytes()
    bitmap = SoftwareBitmap(BitmapPixelFormat.GRAY8, *crop.size)
    bitmap.copy_from_buffer(data)

    async def recognize():
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            return []
        result = await engine.recognize_async(bitmap)
        return [(line.text.casefold(), line.words[0].bounding_rect) for line in result.lines if line.words]

    lines = asyncio.run(recognize())
    for title, heading in lines:
        if "waktu bertolak" not in title:
            continue
        for text, rect in lines:
            if abs(rect.x - heading.x) > 28 or not 15 < rect.y - heading.y < 72:
                continue
            point = (left + (rect.x + rect.width / 2) / scale, top + (rect.y + rect.height / 2) / scale)
            if text.split()[:1] == ["senja"]:
                return "maghrib", point
            words = text.split()
            for value in ("malam", "maghrib"):
                if value in words:
                    return value, point
            return text, point
    return None, None
