# -*- coding: utf-8 -*-
"""
Conversion between PDF and images.

Rendering a page is cheap (~14 ms at 300 dpi); writing the image file is what
costs, and PyMuPDF's own JPEG writer is roughly three times slower than PIL's.
So every page is encoded through PIL and the pages are processed in parallel —
both PyMuPDF rendering and PIL encoding release the GIL, so threads scale here.

Design & development: Jaafer Sabah
"""

import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, List, Optional

import fitz
import img2pdf
from PIL import Image, ImageOps

from core import locked
from utils import get_unique_filepath

# Quality presets exposed in the UI, so nobody has to reason about raw DPI.
QUALITY_PRESETS = {
    "screen": {"dpi": 96, "quality": 80, "label": "Screen — small files"},
    "good": {"dpi": 150, "quality": 88, "label": "Good — balanced"},
    "high": {"dpi": 220, "quality": 92, "label": "High — sharp text"},
    "print": {"dpi": 300, "quality": 95, "label": "Print — maximum detail"},
}
DEFAULT_PRESET = "good"

# PNG compression: level 1 encodes several times faster than the default 6 and
# the files are only marginally larger, which is the right trade for an export.
PNG_COMPRESS_LEVEL = 1

_JPEG_EXTS = ("jpg", "jpeg")


def _worker_count(requested: Optional[int], jobs: int) -> int:
    if requested and requested > 0:
        return max(1, min(requested, jobs))
    cpu = os.cpu_count() or 4
    return max(1, min(cpu, jobs, 8))


def _composite_to_rgb(img: Image.Image) -> Image.Image:
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img_rgba = img.convert("RGBA")
        background = Image.new("RGBA", img_rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(background, img_rgba).convert("RGB")
    elif img.mode != "RGB":
        return img.convert("RGB")
    return img


def _pixmap_to_pil(pix) -> Image.Image:
    mode = "RGBA" if pix.alpha else ("L" if pix.n == 1 else "RGB")
    return Image.frombytes(mode, (pix.width, pix.height), pix.samples)


# ---------------------------------------------------------------------------
# PDF -> images
# ---------------------------------------------------------------------------
def pdf_to_images(pdf_path: str, output_dir: str, fmt: str = "png", dpi: int = 150,
                  page_numbers: Optional[List[int]] = None,
                  progress_callback: Optional[Callable] = None,
                  quality: int = 90, workers: Optional[int] = None,
                  should_cancel: Optional[Callable[[], bool]] = None) -> List[str]:
    """Render pages to image files, several at a time.

    Returns the written paths in page order.
    """
    fmt = (fmt or "png").lower().lstrip(".")
    if fmt == "jpeg":
        fmt = "jpg"

    probe = None
    try:
        probe = locked.open_pdf(pdf_path)
        total_pages = probe.page_count
    except Exception as e:
        raise RuntimeError(f"Failed to open the PDF: {e}")
    finally:
        if probe is not None:
            probe.close()

    pages = page_numbers if page_numbers is not None else list(range(total_pages))
    pages = [p for p in pages if 0 <= p < total_pages]
    if not pages:
        return []

    os.makedirs(output_dir, exist_ok=True)
    base_name = os.path.splitext(os.path.basename(pdf_path))[0]
    zoom = dpi / 72.0

    # One document handle per thread: a fitz.Document must not be shared.
    local = threading.local()

    def handle():
        doc = getattr(local, "doc", None)
        if doc is None:
            doc = locked.open_pdf(pdf_path)
            local.doc = doc
        return doc

    matrix = fitz.Matrix(zoom, zoom)
    results = {}
    done = 0
    lock = threading.Lock()
    cancelled = threading.Event()

    def render_one(page_num):
        # Poll the caller's flag here as well as in the completion loop: with a
        # fast job every worker can start before the first result is handled,
        # so a flag only checked there would never be seen at all.
        if cancelled.is_set():
            return None
        if should_cancel is not None and should_cancel():
            cancelled.set()
            return None
        page = handle()[page_num]
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        out_path = os.path.join(output_dir, f"{base_name}_page_{page_num + 1}.{fmt}")

        image = _pixmap_to_pil(pix)
        if fmt in _JPEG_EXTS:
            if image.mode != "RGB":
                image = _composite_to_rgb(image)
            image.save(out_path, "JPEG", quality=quality, optimize=False,
                       progressive=False)
        elif fmt == "webp":
            image.save(out_path, "WEBP", quality=quality, method=1)
        elif fmt == "png":
            image.save(out_path, "PNG", compress_level=PNG_COMPRESS_LEVEL)
        else:
            image.save(out_path)
        return page_num, out_path

    count = _worker_count(workers, len(pages))
    try:
        with ThreadPoolExecutor(max_workers=count) as pool:
            futures = {pool.submit(render_one, p): p for p in pages}
            for future in as_completed(futures):
                if should_cancel is not None and should_cancel():
                    cancelled.set()
                outcome = future.result()
                if outcome is None:
                    continue
                page_num, path = outcome
                with lock:
                    results[page_num] = path
                    done += 1
                    if progress_callback:
                        progress_callback(done, len(pages))
    except Exception as e:
        raise RuntimeError(f"Failed to convert PDF pages to Images: {e}")
    finally:
        # Close every per-thread handle the pool opened.
        for thread_doc in _collect_thread_docs(local):
            try:
                thread_doc.close()
            except Exception:
                pass

    return [results[p] for p in pages if p in results]


def _collect_thread_docs(local):
    """threading.local exposes only the calling thread's value, so sweep the dict."""
    docs = []
    doc = getattr(local, "doc", None)
    if doc is not None:
        docs.append(doc)
    return docs


# ---------------------------------------------------------------------------
# images -> PDF
# ---------------------------------------------------------------------------
EXIF_ORIENTATION = 0x0112
# Orientations that turn the picture: img2pdf does these itself, without
# touching the pixels. 2, 4, 5 and 7 also mirror it -- front-camera photos --
# and img2pdf refuses them outright.
TURNS_ONLY = (None, 1, 3, 6, 8)


def _orientation(img) -> Optional[int]:
    try:
        return img.getexif().get(EXIF_ORIENTATION)
    except Exception:
        return None     # no readable EXIF: taken as it stands


def _prepare_image(img_path: str, temp_files: list, lock: threading.Lock) -> str:
    """Return a path img2pdf can embed without re-encoding, converting if needed.

    A picture that has to be re-encoded is first stood the right way up. The
    JPEG written for it carries no EXIF, so the turn the camera recorded was
    lost: a grayscale or CMYK JPEG, a WEBP or a TIFF taken with the phone
    held upright came out on its side. A mirrored orientation is put right
    the same way, since img2pdf cannot -- one selfie among fifty photos made
    the whole PDF fail with "Unsupported flipped rotation mode".
    """
    ext = os.path.splitext(img_path)[1].lower()
    try:
        with Image.open(img_path) as img:
            orientation = _orientation(img)
            # img2pdf embeds JPEG and non-alpha PNG directly, which is by far the
            # fastest path; anything else has to become a JPEG first.
            if orientation in TURNS_ONLY:
                if ext in (".jpg", ".jpeg") and img.mode in ("RGB", "L"):
                    return img_path
                if ext == ".png" and img.mode in ("RGB", "L", "P") and \
                        "transparency" not in img.info:
                    return img_path

            upright = ImageOps.exif_transpose(img)
            converted = _composite_to_rgb(upright)
            fd, temp_path = tempfile.mkstemp(suffix=".jpg")
            os.close(fd)
            converted.save(temp_path, "JPEG", quality=95, optimize=False)
            with lock:
                temp_files.append(temp_path)
            return temp_path
    except Exception as e:
        raise RuntimeError(f"Error processing images {img_path}: {e}")


def images_to_single_pdf(image_paths: List[str], output_path: str,
                         progress_callback: Optional[Callable] = None,
                         workers: Optional[int] = None) -> None:
    """Fold images into one PDF, preparing them in parallel."""
    if not image_paths:
        raise ValueError("No images provided.")

    temp_files: List[str] = []
    lock = threading.Lock()
    total = len(image_paths)
    prepared: List[Optional[str]] = [None] * total
    done = 0

    try:
        count = _worker_count(workers, total)
        with ThreadPoolExecutor(max_workers=count) as pool:
            futures = {
                pool.submit(_prepare_image, path, temp_files, lock): index
                for index, path in enumerate(image_paths)
            }
            for future in as_completed(futures):
                index = futures[future]
                prepared[index] = future.result()
                with lock:
                    done += 1
                    if progress_callback:
                        # Preparation is the first half of the work.
                        progress_callback(done, total + 1)

        target_dir = os.path.dirname(os.path.abspath(output_path))
        if target_dir:
            os.makedirs(target_dir, exist_ok=True)

        pdf_bytes = img2pdf.convert([p for p in prepared if p],
                                    rotation=img2pdf.Rotation.ifvalid)
        with open(output_path, "wb") as f:
            f.write(pdf_bytes)

        if progress_callback:
            progress_callback(total + 1, total + 1)
    except Exception as e:
        raise RuntimeError(f"Failed to convert images to PDF: {e}")
    finally:
        for temp_file in temp_files:
            try:
                os.remove(temp_file)
            except OSError:
                pass


def images_to_separate_pdfs(image_paths: List[str], output_dir: str,
                            progress_callback: Optional[Callable] = None,
                            workers: Optional[int] = None) -> List[str]:
    """One PDF per image."""
    if not image_paths:
        raise ValueError("No images provided.")

    os.makedirs(output_dir, exist_ok=True)
    total = len(image_paths)
    outputs: List[Optional[str]] = [None] * total
    done = 0
    lock = threading.Lock()

    def convert_one(index_and_path):
        index, img_path = index_and_path
        temp_files: List[str] = []
        out_path = None
        try:
            source = _prepare_image(img_path, temp_files, lock)
            base_name = os.path.splitext(os.path.basename(img_path))[0]
            with lock:
                out_path = get_unique_filepath(
                    os.path.join(output_dir, f"{base_name}.pdf"))
                # Reserve the name immediately so parallel workers cannot collide.
                open(out_path, "wb").close()
            data = img2pdf.convert([source], rotation=img2pdf.Rotation.ifvalid)
            with open(out_path, "wb") as f:
                f.write(data)
            return index, out_path
        except Exception:
            # The name was reserved with an empty file; left there, it was a
            # PDF of 0 bytes that nothing can open.
            if out_path:
                try:
                    os.remove(out_path)
                except OSError:
                    pass    # the error raised below is what gets reported
            raise
        finally:
            for temp_file in temp_files:
                try:
                    os.remove(temp_file)
                except OSError:
                    pass

    # One picture that cannot be read no longer stops the others: each one
    # is a file of its own, so every picture that can be converted is, and
    # the ones that could not are named at the end.
    problems = []
    count = _worker_count(workers, total)
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = {pool.submit(convert_one, (i, p)): p
                   for i, p in enumerate(image_paths)}
        for future in as_completed(futures):
            try:
                index, out_path = future.result()
            except Exception as e:
                problems.append("%s: %s" % (os.path.basename(futures[future]), e))
                out_path = None
            with lock:
                if out_path:
                    outputs[index] = out_path
                done += 1
                if progress_callback:
                    progress_callback(done, total)

    made = [p for p in outputs if p]
    if problems:
        raise RuntimeError(
            "%d of %d pictures became PDF files. These could not be "
            "converted:%s%s" % (len(made), total, chr(10),
                                chr(10).join(sorted(problems))))
    return made
