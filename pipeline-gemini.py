import os
import requests
import subprocess
import imageio_ffmpeg
from google.generativeai import GenerativeModel
import google.generativeai as genai
import edge_tts
import asyncio
from moviepy import (
    VideoFileClip,
    AudioFileClip,
    CompositeAudioClip,
    concatenate_videoclips,
    vfx,
    afx
)

# Configure your API keys here or via .env
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "YOUR_PIXABAY_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY")

genai.configure(api_key=GEMINI_API_KEY)

# ==========================================
# STEP 1: GENERATE US-DOCUMENTARY SCRIPT
# ==========================================
def generate_video_plan(topic: str) -> dict:
    print(f"\n[1/4] Generating US-Documentary style script & cinematic keywords for: '{topic}'...")

    prompt = f"""
    You are a professional senior historical documentary writer for a high-end YouTube channel targeting a US audience.
    Write a gripping, fast-paced, and historically immersive 50-to-60-second YouTube Short script about: {topic}.
    
    TONE & STYLE GUIDELINES FOR US AUDIENCES:
    - Hook the viewer instantly in the first 3 seconds with a high-stakes question or statement.
    - Use sophisticated, dramatic vocabulary (e.g., "unrivaled dominance", "shadows of history", "ironclad resolve").
    - Keep sentences punchy and optimized for retention.
    
    CRITICAL INSTRUCTION FOR STOCK CLIPS:
    Provide exactly 4 distinct, highly visual cinematic search queries for Pixabay that match western documentary aesthetics (dramatic lighting, smoke, slow motion, grand scales).
    - Scene 1: Opening hook/cinematic establishing shot.
    - Scene 2: Rise, build-up, or preparation.
    - Scene 3: Climax, conflict, or turning point.
    - Scene 4: Legacy, aftermath, or concluding epic frame.
    
    Return ONLY valid JSON with these exact keys:
    {{
        "title": "Compelling YouTube Title (max 70 chars)",
        "description": "Engaging description with hooks and tags",
        "tags": ["history", "documentary", "historical", "battles", "shorts"],
        "narration": "The spoken narration only. No stage directions, no timestamps, no brackets.",
        "search_queries": [
            "cinematic establishing shot query",
            "action or buildup query",
            "dramatic conflict query",
            "epic cinematic legacy query"
        ]
    }}
    """

    model = GenerativeModel("gemini-3.8-flash")
    response = model.generate_content(prompt)
    
    # Clean up and parse JSON response
    import json
    text = response.text.strip()
    if text.startswith("```json"):
        text = text[7:-3].strip()
    elif text.startswith("```"):
        text = text[3:-3].strip()
        
    plan = json.loads(text)
    return plan

# ==========================================
# STEP 2: GENERATE NEURAL VOICEOVER (US ACCENT)
# ==========================================
async def _generate_voiceover_async(text: str, output_path: str):
    # Using a professional US English neural voice (Christopher or Eric work best for documentaries)
    voice = "en-US-ChristopherNeural"
    communicate = edge_tts.Communicate(text, voice, rate="+5%", pitch="+0Hz")
    await communicate.save(output_path)

def generate_voiceover(narration: str, output_path: str = "output/voiceover.mp3") -> str:
    print("\n[2/4] Generating premium US-accent neural voiceover...")
    os.makedirs("output", exist_ok=True)
    asyncio.run(_generate_voiceover_async(narration, output_path))
    print(f"      -> Voiceover saved to {output_path}")
    return output_path

# ==========================================
# STEP 3: FETCH & CLEAN STOCK CLIPS (PIXABAY)
# ==========================================
def fetch_pixabay_clips(queries: list, video_index: int) -> list:
    print(f"\n[3/4] Fetching high-end cinematic stock clips from Pixabay...")
    clip_dir = f"output/stock_clips_{video_index}"
    os.makedirs(clip_dir, exist_ok=True)
    clip_paths = []

    if not PIXABAY_API_KEY:
        raise ValueError("PIXABAY_API_KEY is missing from your .env file!")

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    for idx, query in enumerate(queries, 1):
        url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={requests.utils.quote(query)}&per_page=3&safesearch=true"
        response = requests.get(url)
        
        if response.status_code == 200:
            data = response.json()
            if data.get("hits"):
                video_files = data["hits"][0]["videos"]
                video_url = video_files.get("large", video_files.get("medium"))["url"]

                raw_path = f"{clip_dir}/raw_scene_{idx}.mp4"
                clean_path = f"{clip_dir}/scene_{idx}.mp4"

                # Download raw file stream
                v_data = requests.get(video_url, stream=True)
                with open(raw_path, "wb") as f:
                    for chunk in v_data.iter_content(chunk_size=1024):
                        if chunk:
                            f.write(chunk)

                # Strip tmcd data streams and re-encode to clean MP4
                try:
                    subprocess.run([
                        ffmpeg_exe, "-y", "-i", raw_path,
                        "-dn", "-map_metadata", "-1",
                        "-map", "0:v:0", "-map", "0:a?",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-fps_mode", "cfr", "-r", "24",
                        clean_path
                    ], check=True)
                    
                    if os.path.exists(raw_path):
                        os.remove(raw_path)
                except Exception as e:
                    print(f"      -> FFmpeg cleaning fallback on scene {idx}: {e}")
                    if os.path.exists(raw_path):
                        os.replace(raw_path, clean_path)

                clip_paths.append(clean_path)
                print(f"      -> Downloaded & cleaned scene {idx}: '{query}'")
                continue

        print(f"      -> Warning: Pixabay query '{query}' failed. Using fallback b-roll.")
        clip_paths.append(clip_paths[-1] if clip_paths else None)

    return clip_paths

# ==========================================
# STEP 4: ASSEMBLE 9:16 VERTICAL VIDEO
# ==========================================
def build_video(audio_path: str, clip_paths: list, output_video: str = "output/final_video.mp4") -> str:
    print("\n[4/4] Assembling 9:16 vertical cinematic documentary video...")
    voice_audio = AudioFileClip(audio_path)
    total_duration = voice_audio.duration

    if not clip_paths:
        raise FileNotFoundError("No video clips were downloaded.")

    target_clip_duration = total_duration / len(clip_paths)
    video_clips = []

    for path in clip_paths:
        clip = VideoFileClip(path, audio=False)
        
        # 1. Resize height to 1920 keeping aspect ratio
        clip = clip.resized(height=1920)
        
        # 2. Center-crop width to exactly 1080px for 9:16 vertical
        x_center = clip.w / 2
        x1 = x_center - 540
        x2 = x_center + 540
        clip = clip.cropped(x1=x1, y1=0, x2=x2, y2=1920)

        # 3. Loop or trim to match target duration per scene
        if clip.duration < target_clip_duration:
            clip = clip.with_effects([vfx.Loop(duration=target_clip_duration)])
        else:
            clip = clip.subclipped(0, target_clip_duration)
            
        video_clips.append(clip)

    final_video = concatenate_videoclips(video_clips, method="compose")

    bgm_path = "assets/bgm.mp3"
    if os.path.exists(bgm_path):
        bgm = AudioFileClip(bgm_path).with_effects([
            afx.AudioLoop(duration=total_duration),
            afx.MultiplyVolume(0.10), # Subtle background cinematic score
            afx.AudioFadeOut(2.0)
        ])
        final_audio = CompositeAudioClip([voice_audio, bgm])
    else:
        final_audio = voice_audio

    final_video = final_video.with_audio(final_audio)
    
    final_video.write_videofile(
        output_video,
        fps=24,
        codec="libx264",
        audio_codec="aac",
        logger=None
    )
    print(f"      -> Final vertical documentary saved at {output_video}")
    return output_video

if __name__ == "__main__":
    # Test topic with global US appeal
    topic = "The Rise and Fall of the Spartan Military State"
    plan = generate_video_plan(topic)
    audio_path = generate_voiceover(plan["narration"])
    clip_paths = fetch_pixabay_clips(plan["search_queries"], video_index=1)
    final_video_path = build_video(audio_path, clip_paths)
    print("\n[✔] Pipeline execution complete. Ready for publishing!")