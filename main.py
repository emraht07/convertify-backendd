import io
import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pdf2docx import Converter
from PIL import Image
from rembg import remove

app = FastAPI(title="Convertify Backend API", version="1.0.0")

# Frontend'den erişim için CORS (canlıda kendi domaininle sınırlandırabilirsin)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "convertify-backend"}


@app.post("/api/remove-bg")
async def remove_background(file: UploadFile = File(...)):
    """Siyah, pembe, beyaz veya karmaşık tüm arka planları AI (rembg) ile siler."""
    try:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Boş dosya gönderildi.")

        # rembg ile gerçek segmentasyon (şeffaf PNG çıktısı)
        output_bytes = remove(raw_bytes)
        return Response(
            content=output_bytes,
            media_type="image/png",
            headers={
                "Content-Disposition": f'attachment; filename="{Path(file.filename or "image").stem}_nobg.png"'
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Arka plan silme hatası: {e}")


@app.post("/api/convert/pdf-to-docx")
async def convert_pdf_to_docx(file: UploadFile = File(...)):
    """PDF dosyasını gerçek, düzenlenebilir Word (.docx) dosyasına çevirir."""
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Lütfen geçerli bir PDF dosyası yükleyin.")

    tmp_dir = tempfile.mkdtemp(prefix="convertify_")
    pdf_path = os.path.join(tmp_dir, "input.pdf")
    docx_name = f"{Path(file.filename).stem}.docx"
    docx_path = os.path.join(tmp_dir, docx_name)

    try:
        content = await file.read()
        with open(pdf_path, "wb") as f:
            f.write(content)

        cv = Converter(pdf_path)
        cv.convert(docx_path, start=0, end=None)
        cv.close()

        return FileResponse(
            path=docx_path,
            filename=docx_name,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF → DOCX dönüşüm hatası: {e}")


@app.post("/api/convert/image")
async def convert_image(
    file: UploadFile = File(...),
    target_format: str = Form("PNG"),
):
    """Görselleri PNG, JPEG, WEBP, BMP, TIFF formatlarına dönüştürür."""
    fmt = target_format.upper()
    if fmt == "JPG":
        fmt = "JPEG"
    if fmt not in {"PNG", "JPEG", "WEBP", "BMP", "TIFF"}:
        raise HTTPException(status_code=400, detail=f"Desteklenmeyen hedef format: {target_format}")

    try:
        raw_bytes = await file.read()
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
        return Response(
            content=out.getvalue(),
            media_type=f"image/{'jpeg' if fmt == 'JPEG' else fmt.lower()}",
            headers={
                "Content-Disposition": f'attachment; filename="{Path(file.filename or "image").stem}.{ext}"'
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Görsel dönüştürme hatası: {e}")
