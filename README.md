# MixVoice Trainer (AI Mixed Voice Training App)

> 한국어 문서: [README.ko.md](README.ko.md)

A local-first web application for practicing mixed voice (mix/passaggio) with any everyday microphone (earbuds, smartphone, USB condenser). Features **automatic mic & room calibration**, **live YIN pitch tracking**, **acoustic DSP analysis (F0, vocal fold closure, 3 kHz resonance, crack/strain detection)**, **A/B loop comparison playback**, and **safety-guarded vocal coaching**.

## Bilingual UI & Mobile / Foldable Support

- **Korean & English Runtime Switch**: Toggle `EN` / `한국어` in the top navigation bar or select your preferred language in `/#/settings`. Both the frontend UI and backend-generated coaching, event descriptions, warnings, and exercise metadata switch seamlessly.
- **Responsive Mobile & Foldable Design**:
  - Collapsible hamburger menu below 720 px, coarse-pointer touch targets (≥ 44 px), safe-area insets, and iOS zoom prevention.
  - Adapts cleanly from narrow foldable cover screens (~344–412 px) to unfolded screens (~673–884 px), dual-segment postures (`horizontal-viewport-segments` / `vertical-viewport-segments`), tablets, and desktops.
  - All analysis canvases use `devicePixelRatio` scaling, pointer-event panning/tapping, and touch-friendly zoom `+`/`−` buttons.
- **Using a Mic on Your Phone (HTTPS Required)**: Browsers block `getUserMedia` over plain LAN HTTP (`http://192.168.x.x:8000`). To record from a phone, expose the app via an HTTPS tunnel such as `ngrok` or `cloudflared`, or enable Chrome's insecure-origin test flag (`chrome://flags/#unsafely-treat-insecure-origin-as-secure`) during local testing.

## Quick Start

Prerequisites: **Python 3.12**, **Node.js (npm)**

1. Run the one-click launcher from the project root:
   ```powershell
   .\start.ps1
   ```
   - On first run, it creates `.venv`, installs `backend/requirements.txt`, builds `frontend/dist`, and starts the server at `http://localhost:8000`.
2. Open [http://localhost:8000](http://localhost:8000) in your browser.

### Manual Run / Development

- Backend tests:
  ```powershell
  cd backend
  ..\.venv\Scripts\python -m pytest -q
  ```
- Start backend server:
  ```powershell
  cd backend
  ..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
  ```
- Build frontend:
  ```powershell
  cd frontend
  npm run build
  ```

## Key Features

1. **Auto Mic & Room Calibration (`/calibration`)**
   - Captures raw PCM audio with browser Echo Cancellation, Noise Suppression, and Auto Gain Control disabled.
   - Measures a 3-second noise floor (SNR) and a speaking baseline ("One, two, three, four, five") to detect clipping, room reverb (RT60), and proximity effect, saving a **1/3-octave mic EQ compensation curve** and **personal baseline LUFS**.
2. **Vocal Range & Bridge (Passaggio) Test (`/range`)**
   - Estimates your lowest note, highest note, and H1-H2 register bridge from a smooth siren glide, displaying them on a piano keyboard and auto-setting your comfortable root key.
3. **Guided Practice & Live Pitch Monitor (`/practice`)**
   - **Built-in Synthetic Guide Exercises** (5-Tone Scale, Octave Siren, Nay Bridge Arpeggio, 1.5-Octave Scale, Lip Trill Glide, Bridge Highlight Phrase).
   - Supports **WAV/MP3 uploads** and **promoting your best take** to a reference guide.
   - 4-beat count-in, synchronized guide playback, and real-time YIN pitch overlay.
4. **Precision Visual Analysis & A/B Loop Player (`/result/:id`)**
   - **Simple Mode / Expert Metrics Toggle**: Switch anytime in the top bar between beginner-friendly explanations with 5-axis vocal subscores and full acoustic metrics (cents, σ, HNR, H1-H2, SFR, Jitter).
   - **Pitch & Register Graph**: Plots your voice (green/yellow/red by accuracy and register) against the guide curve and ±25 cents tolerance bands, with zoom, pan, and frame tooltips.
   - **Note-by-Note Breakdown**: Inspect each note for flat/sharp drift, onset scoop, pitch cracks, register flips, dropouts, or pressed strain.
   - **A/B Comparison Player**: Loops `[Reference → Your Voice]` over any selected problem window (±0.5s margin).
5. **Song & Free Singing Analyzer (`/analyze`)**
   - Analyze any song clip (WAV/MP3/FLAC/OGG, with optional backing-track vocal separation) or free mic recording without a guide to inspect **registers**, **vowels**, and **consonant onsets** on a 3-tier timeline, then convert any analyzed phrase into a practice reference.

## 100% Local AI Coaching (No API Key Required)

1. **Local Precision Engine (Default)**: Evaluates 5 vocal axes + an SLS/CVT vocal knowledge base completely offline.
2. **Local Small LLM (Ollama, Free & Offline)**: Run `ollama serve` and pull a model (e.g., `ollama pull qwen2.5:7b` or `gemma3:4b`), then select **Local Small LLM (Ollama)** in `/#/settings`.
3. **Cloud Gemini (Optional)**: Copy `backend/.env.example` to `backend/.env` and set `GEMINI_API_KEY` to enable multimodal Gemini coaching on 3s problem clips (automatically falls back to the local engine on timeout or validation failure).
