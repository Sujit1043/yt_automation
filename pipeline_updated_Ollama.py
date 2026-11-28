import os
import json
import asyncio
import requests
import subprocess
import imageio_ffmpeg
import edge_tts
import whisper
from dotenv import load_dotenv

from moviepy import (
    VideoFileClip,
    AudioFileClip,
    CompositeAudioClip,
    concatenate_videoclips,
    TextClip,
    CompositeVideoClip,
    vfx,
    afx
)

import google.oauth2.credentials
import google_auth_oauthlib.flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Load environment variables from .env
load_dotenv()
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY")

# ==========================================
# STEP 1: GENERATE FULL-LENGTH US SCRIPT (LOCAL OLLAMA)
# ==========================================
def generate_video_plan(topic: str) -> dict:
    print(f"\n[1/7] Generating full-length US-Documentary script locally via Ollama for: '{topic}'...")

    prompt = f"""
    You are a professional senior historical documentary writer for a high-end YouTube channel ("History Archive") targeting a US audience.
    Write a gripping, fast-paced, and historically accurate FULL 50-to-60-second YouTube Short script about: {topic}.
    
    CRITICAL LENGTH INSTRUCTION:
    The narration text MUST be between 130 and 150 words long to ensure it lasts a full 50 to 60 seconds when spoken. Do not cut short.
    
    TONE & STYLE GUIDELINES FOR US AUDIENCES:
    - Hook the viewer instantly in the first 3 seconds with a high-stakes question or dramatic statement.
    - Use authoritative, cinematic vocabulary (e.g., "unrivaled dominance", "shadows of history", "ironclad resolve").
    - Keep sentences punchy and optimized for retention.
    
    CRITICAL INSTRUCTION FOR STOCK CLIPS:
    Provide exactly 4 distinct, concrete, highly visual cinematic search queries for Pixabay that match western documentary aesthetics.
    - Scene 1: Opening hook / cinematic establishing shot.
    - Scene 2: Rise, build-up, or preparation.
    - Scene 3: Climax, conflict, or turning point.
    - Scene 4: Legacy, aftermath, or concluding epic frame.
    
    Return ONLY valid JSON with these exact keys:
    {{
        "title": "Compelling YouTube Title (max 70 chars)",
        "description": "Engaging description with hooks and hashtags",
        "tags": ["history", "documentary", "historical", "battles", "shorts"],
        "narration": "Full narration text, 130 to 150 words long. No stage directions, no timestamps, no brackets.",
        "search_queries": [
            "cinematic establishing shot query",
            "action or buildup query",
            "dramatic conflict query",
            "epic cinematic legacy query"
        ]
    }}
    """

    response = requests.post(
        "http://localhost:11434/api/generate",
        json={
            "model": "llama3.2",
            "prompt": prompt,
            "format": "json",
            "stream": False,
            "options": {
                "num_predict": 1000,
                "temperature": 0.7
            }
        }
    )
    response.raise_for_status()
    raw_text = response.json()["response"]
    plan = json.loads(raw_text)
    
    word_count = len(plan.get("narration", "").split())
    print(f"      -> Title: {plan.get('title')}")
    print(f"      -> Narration Length: {word_count} words")
    return plan


# ==========================================
# STEP 2: GENERATE NEURAL VOICEOVER (US ACCENT)
# ==========================================
async def _generate_voiceover_async(text: str, output_path: str):
    voice = "en-US-ChristopherNeural"
    communicate = edge_tts.Communicate(text, voice, rate="+5%", pitch="+0Hz")
    await communicate.save(output_path)

def generate_voiceover(narration: str, output_path: str = "output/voiceover.mp3") -> str:
    print("\n[2/7] Generating premium US-accent neural voiceover...")
    os.makedirs("output", exist_ok=True)
    asyncio.run(_generate_voiceover_async(narration, output_path))
    print(f"      -> Voiceover saved to {output_path}")
    return output_path


# ==========================================
# STEP 3: FETCH & CLEAN STOCK CLIPS (PIXABAY)
# ==========================================
def fetch_pixabay_clips(queries: list, video_index: int = 1) -> list:
    print(f"\n[3/7] Fetching & cleaning cinematic stock clips from Pixabay...")
    clip_dir = f"output/stock_clips_{video_index}"
    os.makedirs(clip_dir, exist_ok=True)
    clip_paths = []

    if not PIXABAY_API_KEY:
        raise ValueError("PIXABAY_API_KEY is missing from your .env file!")

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    fallback_queries = ["ancient ruins cinematic", "dramatic storm clouds", "medieval sword fire", "epic mountain sunset"]

    for idx, query in enumerate(queries, 1):
        search_terms = [query, fallback_queries[(idx - 1) % len(fallback_queries)]]
        downloaded = False

        for term in search_terms:
            url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={requests.utils.quote(term)}&per_page=3&safesearch=true"
            response = requests.get(url)

            if response.status_code == 200:
                data = response.json()
                if data.get("hits"):
                    video_files = data["hits"][0]["videos"]
                    video_url = video_files.get("large", video_files.get("medium"))["url"]

                    raw_path = f"{clip_dir}/raw_scene_{idx}.mp4"
                    clean_path = f"{clip_dir}/scene_{idx}.mp4"

                    v_data = requests.get(video_url, stream=True)
                    with open(raw_path, "wb") as f:
                        for chunk in v_data.iter_content(chunk_size=1024):
                            if chunk:
                                f.write(chunk)

                    try:
                        subprocess.run([
                            ffmpeg_exe, "-y", "-i", raw_path,
                            "-dn", "-map_metadata", "-1",
                            "-map", "0:v:0", "-map", "0:a?",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-fps_mode", "cfr", "-r", "24",
                            clean_path
                        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

                        if os.path.exists(raw_path):
                            os.remove(raw_path)
                    except Exception as e:
                        if os.path.exists(raw_path):
                            os.replace(raw_path, clean_path)

                    clip_paths.append(clean_path)
                    print(f"      -> Downloaded & cleaned scene {idx}: '{term}'")
                    downloaded = True
                    break

        if not downloaded:
            raise RuntimeError(f"Failed to fetch any stock footage for scene {idx}.")

    return clip_paths


# ==========================================
# STEP 4: TRANSCRIBE AUDIO FOR DYNAMIC CAPTIONS
# ==========================================
def transcribe_audio(audio_path: str) -> list:
    print("\n[4/7] Transcribing voiceover timestamps using Whisper...")
    # Using 'tiny' or 'base' model for fast local M-series Mac execution
    model = whisper.load_model("base")
    result = model.transcribe(audio_path, word_timestamps=True)
    
    words_list = []
    for segment in result["segments"]:
        for word_info in segment.get("words", []):
            words_list.append({
                "word": word_info["word"].strip().upper(),
                "start": word_info["start"],
                "end": word_info["end"]
            })
    print(f"      -> Extracted {len(words_list)} timestamped words for captions.")
    return words_list


# ==========================================
# STEP 5: ASSEMBLE 9:16 VIDEO & BURN CAPTIONS
# ==========================================
def build_video(audio_path: str, clip_paths: list, words_list: list, output_video: str = "output/final_video.mp4") -> str:
    print("\n[5/7] Assembling 9:16 vertical video and overlaying dynamic captions...")
    voice_audio = AudioFileClip(audio_path)
    total_duration = voice_audio.duration

    if not clip_paths:
        raise FileNotFoundError("No video clips were downloaded.")

    target_clip_duration = total_duration / len(clip_paths)
    video_clips = []

    for path in clip_paths:
        clip = VideoFileClip(path, audio=False)
        clip = clip.resized(height=1920)

        x_center = clip.w / 2
        x1 = x_center - 540
        x2 = x_center + 540
        clip = clip.cropped(x1=x1, y1=0, x2=x2, y2=1920)

        if clip.duration < target_clip_duration:
            clip = clip.with_effects([vfx.Loop(duration=target_clip_duration)])
        else:
            clip = clip.subclipped(0, target_clip_duration)

        video_clips.append(clip)

    base_video = concatenate_videoclips(video_clips, method="compose")

    # Generate word-by-word or 3-word chunk subtitle clips
    # Generate word-by-word or 3-word chunk subtitle clips
    subtitle_clips = []
    chunk_size = 3  # Display 3 words at a time for optimal Shorts readability
    
    for i in range(0, len(words_list), chunk_size):
        chunk = words_list[i:i + chunk_size]
        if not chunk:
            continue
            
        text_chunk = " ".join([w["word"] for w in chunk])
        start_time = chunk[0]["start"]   # <--- FIX: Added [0] index here
        end_time = chunk[-1]["end"]
        duration = max(end_time - start_time, 0.4) # Minimum display time

        try:
            txt_clip = (
                TextClip(
                    text=text_chunk,
                    font="Arial-Bold",
                    font_size=75,
                    color="white",
                    stroke_color="black",
                    stroke_width=4,
                    text_align="center",
                    method="caption",
                    size=(900, 300)
                )
                .with_start(start_time)
                .with_duration(duration)
                .with_position(("center", 1200)) # Positioned lower-middle on the 9:16 screen
            )
            subtitle_clips.append(txt_clip)
        except Exception:
            # Fallback if TextClip font path varies on macOS
            pass

    # Composite video with captions
    final_video = CompositeVideoClip([base_video] + subtitle_clips)

    bgm_path = "assets/bgm.mp3"
    if os.path.exists(bgm_path):
        bgm = AudioFileClip(bgm_path).with_effects([
            afx.AudioLoop(duration=total_duration),
            afx.MultiplyVolume(0.10),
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
    print(f"      -> Final captioned video saved at {output_video}")
    return output_video


# ==========================================
# STEP 6: GENERATE THUMBNAIL FRAME
# ==========================================
def generate_thumbnail(video_path: str, output_thumbnail: str = "output/thumbnail.jpg") -> str:
    print("\n[6/7] Extracting eye-catching thumbnail frame...")
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    try:
        subprocess.run([
            ffmpeg_exe, "-y", "-ss", "00:00:03", "-i", video_path,
            "-vframes", "1", "-q:v", "2", output_thumbnail
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        print(f"      -> Thumbnail saved at {output_thumbnail}")
    except Exception as e:
        print(f"      -> Thumbnail warning: {e}")
    return output_thumbnail


# ==========================================
# STEP 7: UPLOAD TO YOUTUBE AS PRIVATE DRAFT
# ==========================================
def upload_to_youtube(video_path: str, plan: dict) -> str:
    print("\n[7/7] Uploading to YouTube as Private Draft...")

    client_secrets_file = "client_secret.json"
    token_file = "token.json"
    scopes = ["https://www.googleapis.com/auth/youtube.upload"]

    credentials = None
    if os.path.exists(token_file):
        credentials = google.oauth2.credentials.Credentials.from_authorized_user_file(token_file, scopes)

    if not credentials or not credentials.valid:
        flow = google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file(client_secrets_file, scopes)
        credentials = flow.run_local_server(port=0)
        with open(token_file, "w") as token:
            token.write(credentials.to_json())

    youtube = build("youtube", "v3", credentials=credentials)

    title = plan.get("title", "History Archive Short")[:85]
    if "#Shorts" not in title:
        title = f"{title} #Shorts"

    body = {
        "snippet": {
            "title": title,
            "description": plan.get("description", "") + "\n\n#History #Documentary #HistoryArchive #Shorts",
            "tags": plan.get("tags", ["history", "documentary"]) + ["Shorts", "HistoryArchive"],
            "categoryId": "27"
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": False
        }
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"      -> Upload progress: {int(status.progress() * 100)}%")

    video_id = response.get("id")
    print(f"      -> Successfully uploaded! Video ID: {video_id}")
    return video_id


# ==========================================
# MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    topic = "The Rise and Fall of the Spartan Military State"
    
    plan = generate_video_plan(topic)
    audio_path = generate_voiceover(plan["narration"])
    clip_paths = fetch_pixabay_clips(plan["search_queries"], video_index=1)
    words_list = transcribe_audio(audio_path)
    final_video_path = build_video(audio_path, clip_paths, words_list)
    generate_thumbnail(final_video_path)
    upload_to_youtube(final_video_path, plan)
    
    print("\n[✔] Pipeline execution complete! Captions, thumbnail, and upload ready.")