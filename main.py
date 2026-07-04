import os
import cv2
import whisper
import yt_dlp
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Inisialisasi aplikasi FastAPI
app = FastAPI(title="AI Auto-Clipper Cloud Production Engine")

# ==========================================
# KONFIGURASI KEAMANAN (CORS)
# ==========================================
# Mengizinkan frontend Netlify kamu untuk menembak API ke server ini
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://autoclipping.netlify.app",  # Domain Netlify kamu
        "http://localhost:3000",             # Untuk uji coba lokal jika diperlukan
        "http://127.0.0.1:5500"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Struktur data input dari Frontend
class ClipRequest(BaseModel):
    url: str
    color: str

# Fungsi pembantu untuk mengubah warna Hex (#00FF00) menjadi BGR OpenCV (0, 255, 0)
def hex_to_bgr(hex_str):
    hex_str = hex_str.lstrip('#')
    rgb = tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))
    return (rgb[2], rgb[1], rgb[0]) # OpenCV menggunakan urutan Biru, Hijau, Merah

# ==========================================
# ENDPOINT UTAMA API
# ==========================================
@app.post("/api/process-clip")
async def process_clip(request: ClipRequest):
    input_file = "downloaded_input.mp4"
    output_clip = "final_viral_clip.mp4"
    
    # Hapus file sisa pemrosesan sebelumnya jika masih menggantung di server
    for f in [input_file, output_clip]:
        if os.path.exists(f):
            os.remove(f)

    # ------------------------------------------
    # LANGKAH 1: DOWNLOAD VIDEO VIA YT-DLP
    # ------------------------------------------
    print("🎬 Memulai proses download video...")
    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]',
        'outtmpl': input_file,
        'quiet': True
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([request.url])
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Gagal mengunduh video dari link: {str(e)}")

    # Verifikasi apakah file berhasil terdownload
    if not os.path.exists(input_file):
        raise HTTPException(status_code=500, detail="Internal Server Error: File input video tidak ditemukan.")

    # ------------------------------------------
    # LANGKAH 2: TRANSKRIP AUDIO VIA WHISPER AI
    # ------------------------------------------
    print("🧠 AI Whisper sedang mendengarkan & mentranskrip suara...")
    try:
        model = whisper.load_model("base")  # Menggunakan model 'base' (cepat & akurat untuk percakapan)
        result = model.transcribe(input_file)
        segments = result.get("segments", [])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal memproses transkrip AI: {str(e)}")

    # ------------------------------------------
    # LANGKAH 3: DETEKSI BAGIAN VIRAL (30 DETIK)
    # ------------------------------------------
    print("🔥 Mencari momen puncak / kata kunci viral...")
    start_time = 0
    end_time = 30
    
    # Kata kunci pemicu retensi penonton tinggi
    viral_keywords = ["gokil", "parah", "anjay", "lucu", "kaget", "rahasia", "tips", "menarik", "wkwk", "bohong"]
    
    for seg in segments:
        text_lower = seg['text'].lower()
        if any(kw in text_lower for kw in viral_keywords):
            # Jika ketemu kata viral, potong mulai dari 2 detik sebelum kata itu terucap
            start_time = max(0, seg['start'] - 2)
            end_time = start_time + 30  # Durasi standar video short/clip 30 detik
            print(f"🎯 Bagian viral ditemukan pada detik {start_time} hingga {end_time}")
            break

    # ------------------------------------------
    # LANGKAH 4: POTONG VIDEO & BURN SUBTITLE BERWARNA
    # ------------------------------------------
    print("✂️ Memulai pemotongan & penempelan subtitle warna via OpenCV...")
    cap = cv2.VideoCapture(input_file)
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    
    if fps == 0 or width == 0 or height == 0:
        raise HTTPException(status_code=500, detail="Gagal membaca komponen/metadata file video.")

    # Format output video kompresi mp4
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_clip, fourcc, fps, (width, height))
    
    start_frame = int(start_time * fps)
    end_frame = int(end_time * fps)
    
    # Arahkan video player ke frame awal potongan
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    current_frame = start_frame
    
    # Dapatkan warna BGR target pilihan user
    target_color = hex_to_bgr(request.color)

    while current_frame <= end_frame:
        ret, frame = cap.read()
        if not ret:
            break
            
        current_sec = current_frame / fps
        
        # Cari teks teks transkrip yang aktif pada detik berjalan ini
        active_text = ""
        for seg in segments:
            if seg['start'] <= current_sec <= seg['end']:
                active_text = seg['text']
                break
                
        # Jika ada teks subtitle yang sedang aktif, cetak ke atas frame video
        if active_text:
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 1.1
            thickness = 3
            
            # Hitung lebar teks agar posisinya otomatis pas di tengah-tengah layar (Center)
            text_size = cv2.getTextSize(active_text, font, font_scale, thickness)[0]
            text_x = int((width - text_size[0]) / 2)
            text_y = int(height - 100) # Posisi margin bawah teks 100 pixel dari bawah
            
            # Efek Bayangan (Shadow) Hitam tebal di belakang teks agar tulisan kontras di segala background
            cv2.putText(frame, active_text, (text_x + 2, text_y + 2), font, font_scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
            # Teks utama dengan warna dinamis dari user
            cv2.putText(frame, active_text, (text_x, text_y), font, font_scale, target_color, thickness, cv2.LINE_AA)
            
        out.write(frame)
        current_frame += 1
        
    # Lepaskan resource pemrosesan video
    cap.release()
    out.release()

    # Pastikan file akhir benar-benar tercipta
    if not os.path.exists(output_clip):
        raise HTTPException(status_code=500, detail="Gagal melakukan rendering output klip video.")
        
    print("🎉 Pemrosesan sukses! Mengirimkan video ke pengguna...")
    # Kirimkan file video mentah (.mp4) kembali ke browser user untuk otomatis di-download
    return FileResponse(output_clip, media_type="video/mp4", filename="viral_clip.mp4")
