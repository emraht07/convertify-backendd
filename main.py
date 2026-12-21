import io
import os
import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pdf2docx import Converter
from PIL import Image
from rembg import remove
from starlette.background import BackgroundTask

app = FastAPI(title="Convertify Backend API", version="1.0.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.api_route("/", methods=["GET", "HEAD"])
def root_check():
    return {"status": "ok", "service": "convertify-backend"}


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health_check():
    return {"status": "ok", "service": "convertify-backend"}


@app.post("/api/remove-bg")
async def remove_background(file: UploadFile = File(...)):
    """Siyah, pembe, beyaz veya karmasik tum arka planlari AI (rembg) ile siler."""
    try:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Bos dosya gonderildi.")

        output_bytes = remove(raw_bytes)
        stem = Path(file.filename or "image").stem
        return Response(
            content=output_bytes,
            media_type="image/png",
            headers={
                "Content-Disposition": f'attachment; filename="{stem}_nobg.png"'
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Arka plan silme hatasi: {e}")


@app.post("/api/convert/pdf-to-docx")
async def convert_pdf_to_docx(file: UploadFile = File(...)):
    """PDF dosyasini duzenlenebilir Word (.docx) belgesine donusturur."""
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Lutfen gecerli bir PDF dosyasi yukleyin.")

    tmp_dir = tempfile.mkdtemp(prefix="convertify_")
    pdf_path = os.path.join(tmp_dir, "input.pdf")
    docx_name = f"{Path(file.filename).stem}.docx"
    docx_path = os.path.join(tmp_dir, docx_name)

    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Bos PDF dosyasi gonderildi.")

        with open(pdf_path, "wb") as f:
            f.write(content)

        cv = Converter(pdf_path)
        cv.convert(docx_path, start=0, end=None)
        cv.close()

        return FileResponse(
            path=docx_path,
            filename=docx_name,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            background=BackgroundTask(shutil.rmtree, tmp_dir, ignore_errors=True),
        )
    except HTTPException:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"PDF -> DOCX donusum hatasi: {e}")


@app.post("/api/convert/image")
async def convert_image(
    file: UploadFile = File(...),
    target_format: str = Form("PNG"),
):
    """Gorselleri PNG, JPEG, WEBP, BMP, TIFF formatlarina donusturur."""
    fmt = target_format.upper()
    if fmt == "JPG":
        fmt = "JPEG"
    if fmt not in {"PNG", "JPEG", "WEBP", "BMP", "TIFF"}:
        raise HTTPException(status_code=400, detail=f"Desteklenmeyen hedef format: {target_format}")

    try:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Bos gorsel dosyasi gonderildi.")

        img = Image.open(io.BytesIO(raw_bytes))

        if fmt in {"JPEG", "BMP"} and img.mode in {"RGBA", "LA", "P"}:
            background = Image.new("RGB", img.size, (255, 255, 255))
            img = img.convert("RGBA")
            background.paste(img, mask=img.split()[-1])
            img = background
        elif fmt == "JPEG":
            img = img.convert("RGB")

        out = io.BytesIO()
        img.save(out, format=fmt, quality=92)
        ext = "jpg" if fmt == "JPEG" else fmt.lower()
        stem = Path(file.filename or "image").stem
        return Response(
            content=out.getvalue(),
            media_type=f"image/{'jpeg' if fmt == 'JPEG' else fmt.lower()}",
            headers={
                "Content-Disposition": f'attachment; filename="{stem}.{ext}"'
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gorsel donusturme hatasi: {e}")
