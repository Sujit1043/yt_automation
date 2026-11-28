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
    ImageClip,
    ColorClip,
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
# STEP 1: READ SCRIPT.TXT & EXTRACT 6 VISUAL SCENES
# ==========================================
def plan_from_txt_file(file_path: str = "script.txt") -> dict:
    print(f"\n[1/7] Reading script from '{file_path}'...")
    
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Could not find '{file_path}'. Please create it in the same directory.")
        
    with open(file_path, "r", encoding="utf-8") as f:
        custom_script = f.read().strip()

    if not custom_script:
        raise ValueError(f"'{file_path}' is empty!")

    print(f"      -> Loaded script ({len(custom_script.split())} words)")
    print("      -> Analyzing text via local Ollama for 6 fast-paced visual scenes...")

    prompt = f"""
    You are a senior historical documentary producer for the YouTube channel "History Archive".
    Analyze the following narration script and generate YouTube metadata and 6 distinct visual search queries for Pixabay stock videos.

    SCRIPT:
    \"\"\"{custom_script}\"\"\"

    CRITICAL INSTRUCTION FOR STOCK CLIPS:
    Provide exactly 6 distinct, concrete, highly visual cinematic search queries for Pixabay that match the chronological flow of the script above (changing visuals roughly every 7-8 seconds).
    - DO NOT use proper names or niche historical terms (Pixabay does not have them).
    - Use strong visual keywords (e.g., "volcano eruption smoke", "ancient stone ruins", "roman colosseum", "archaeologist digging", "burning fire embers", "dramatic dark clouds").

    Return ONLY valid JSON with these exact keys:
    {{
        "title": "Compelling YouTube Title (max 70 chars)",
        "description": "Engaging description with hooks and hashtags",
        "tags": ["history", "documentary", "historical", "shorts"],
        "search_queries": [
            "scene 1 visual query",
            "scene 2 visual query",
            "scene 3 visual query",
            "scene 4 visual query",
            "scene 5 visual query",
            "scene 6 visual query"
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
                "temperature": 0.4
            }
        }
    )
    response.raise_for_status()
    plan = json.loads(response.json()["response"])
    plan["narration"] = custom_script
    
    queries = plan.get("search_queries", [])
    while len(queries) < 6:
        queries.append("ancient ruins dramatic light")
    plan["search_queries"] = queries[:6]
    
    print(f"      -> Title: {plan.get('title')}")
    print(f"      -> 6 Scene Queries: {plan['search_queries']}")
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
    print(f"\n[3/7] Fetching & cleaning 6 cinematic stock clips from Pixabay...")
    clip_dir = f"output/stock_clips_{video_index}"
    os.makedirs(clip_dir, exist_ok=True)
    clip_paths = []

    if not PIXABAY_API_KEY:
        raise ValueError("PIXABAY_API_KEY is missing from your .env file!")

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    fallback_queries = [
        "ancient ruins cinematic",
        "volcano smoke eruption",
        "dramatic storm clouds",
        "fire embers dark",
        "old stone temple",
        "epic mountain sunset"
    ]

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
                    except Exception:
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
# STEP 5: ASSEMBLE 9:16 VIDEO WITH ZOOM, DARK TINT, OUTRO & CONTINUOUS CAPTIONS
# ==========================================
def build_video(audio_path: str, clip_paths: list, words_list: list, output_video: str = "output/final_video.mp4") -> str:
    print("\n[5/7] Assembling 9:16 video with Ken Burns zoom, dark tint, outro & continuous captions...")
    voice_audio = AudioFileClip(audio_path)
    narration_duration = voice_audio.duration

    if not clip_paths:
        raise FileNotFoundError("No video clips were downloaded.")

    outro_duration = 2.5
    main_broll_duration = max(narration_duration - outro_duration, 5.0)
    target_clip_duration = main_broll_duration / len(clip_paths)
    
    video_clips = []

    # 1. Process 6 main B-roll clips with smooth zoom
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

        clip = clip.resized(lambda t: 1.0 + 0.12 * (t / target_clip_duration))
        clip = clip.cropped(x_center=clip.w / 2, y_center=clip.h / 2, width=1080, height=1920)

        video_clips.append(clip)

    # 2. Append Custom Outro Image at the end
    outro_path = "outro.png"
    if not os.path.exists(outro_path):
        outro_path = "outro.jpg"

    if os.path.exists(outro_path):
        print(f"      -> Found custom outro image '{outro_path}', appending for {outro_duration}s...")
        outro_clip = ImageClip(outro_path).resized(height=1920)
        ox_center = outro_clip.w / 2
        outro_clip = outro_clip.cropped(x1=ox_center - 540, y1=0, x2=ox_center + 540, y2=1920).with_duration(outro_duration)
        video_clips.append(outro_clip)

    base_video = concatenate_videoclips(video_clips, method="compose")

    # 3. Add a dark cinematic tint layer so white/yellow captions pop cleanly
    dark_overlay = (
        ColorClip(size=(1080, 1920), color=(0, 0, 0))
        .with_opacity(0.3)
        .with_duration(base_video.duration)
    )

    # 4. Generate continuous bold word-by-word captions
    subtitle_clips = []
    chunk_size = 2  # 2 words at a time for maximum readability and zero gaps
    
    for i in range(0, len(words_list), chunk_size):
        chunk = words_list[i:i + chunk_size]
        if not chunk:
            continue
            
        text_chunk = " ".join([w["word"] for w in chunk])
        start_time = chunk[0]["start"]
        
        if i + chunk_size < len(words_list):
            end_time = words_list[i + chunk_size]["start"]
        else:
            end_time = chunk[-1]["end"] + 0.5

        duration = max(end_time - start_time, 0.4)

        try:
            txt_clip = (
                TextClip(
                    text=text_chunk,
                    font="Arial-Bold",
                    font_size=85,
                    color="#FFD700",       # Bold documentary gold/yellow text
                    stroke_color="black",
                    stroke_width=6,
                    text_align="center",
                    method="caption",
                    size=(1000, 350)
                )
                .with_start(start_time)
                .with_duration(duration)
                .with_position(("center", 1150))
            )
            subtitle_clips.append(txt_clip)
        except Exception as e:
            print(f"      -> Caption warning on chunk '{text_chunk}': {e}")

    final_video = CompositeVideoClip([base_video, dark_overlay] + subtitle_clips)

    # 5. Background music mixing
    bgm_path = "assets/bgm.mp3"
    if os.path.exists(bgm_path):
        bgm = AudioFileClip(bgm_path).with_effects([
            afx.AudioLoop(duration=final_video.duration),
            afx.MultiplyVolume(0.12),
            afx.AudioFadeOut(2.5)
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
    print(f"      -> Final video with continuous bold captions saved at {output_video}")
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

    client_secrets_file = "client_secrets.json"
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

if __name__ == "__main__":
    plan = plan_from_txt_file("script.txt")
    audio_path = generate_voiceover(plan["narration"])
    clip_paths = fetch_pixabay_clips(plan["search_queries"], video_index=1)
    words_list = transcribe_audio(audio_path)
    final_video_path = build_video(audio_path, clip_paths, words_list)
    generate_thumbnail(final_video_path)
    upload_to_youtube(final_video_path, plan)
    
    print("\n[✔] Pipeline execution complete with continuous bold captions & custom outro!")