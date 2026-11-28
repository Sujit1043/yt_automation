import os
import json
import asyncio
import requests
import edge_tts
import subprocess
import imageio_ffmpeg
import google.oauth2.credentials
import google_auth_oauthlib.flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from dotenv import load_dotenv
from openai import OpenAI
from google import genai
from moviepy import VideoFileClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips
import moviepy.audio.fx as afx
import moviepy.video.fx as vfx
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


# ==========================================
# STEP 1: GENERATE SCRIPT & SEARCH QUERIES
# ==========================================
def generate_video_plan(topic: str) -> dict:
    print(f"\n[1/4] Generating historical script & search keywords for: '{topic}'...")

    prompt = f"""
    Write an engaging, historically accurate 45-to-60-second YouTube narration script about: {topic}.
    
    CRITICAL INSTRUCTION FOR SEARCH QUERIES: 
    Provide 4 short, highly visual cinematic stock footage keywords for Pixabay. DO NOT use proper names, specific historical figures, or niche regional terms (Pixabay does not have them). Instead, use broad, high-end visual b-roll descriptors like "ancient wooden sailing ship storm", "medieval stone fortress walls", "ancient sword combat cinematic", or "dramatic ocean waves crashing".
    
    Return ONLY valid JSON with these exact keys:
    {{
        "title": "Catchy YouTube Title (max 70 chars)",
        "description": "Engaging YouTube description with hashtags",
        "tags": ["history", "documentary", "facts", "battles"],
        "narration": "The spoken narration only. No stage directions, no timestamps, no brackets.",
        "search_queries": [
            "broad visual query 1",
            "broad visual query 2",
            "broad visual query 3",
            "broad visual query 4"
        ]
    }}
    """

    # 1. Primary: Local Ollama (llama3.2)
    try:
        local_client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
        res = local_client.chat.completions.create(
            model="llama3.2",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.7,
        )
        plan = json.loads(res.choices[0].message.content)
        print(f"      -> Script ready via Local Llama 3.2: {plan['title']}")
        return plan
    except Exception:
        pass

    # 2. Backup: Google Gemini
    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    raw_text = response.text.strip().strip("`").replace("json\n", "", 1).strip()
    plan = json.loads(raw_text)
    print(f"      -> Script ready via Gemini: {plan['title']}")
    return plan


# ==========================================
# STEP 2: GENERATE NEURAL VOICEOVER
# ==========================================
async def _create_audio(text: str, output_file: str, voice: str):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_file)

def generate_voiceover(narration_text: str, output_path: str = "output/voiceover.mp3") -> str:
    print("\n[2/4] Generating neural voiceover...")
    os.makedirs("output", exist_ok=True)
    asyncio.run(_create_audio(narration_text, output_path, "en-US-ChristopherNeural"))
    print(f"      -> Voiceover saved to {output_path}")
    return output_path


# ==========================================
# STEP 3: FETCH STOCK VIDEOS INSTANTLY (PIXABAY)
# ==========================================
# ==========================================
# STEP 3: FETCH STOCK VIDEOS & STRIP METADATA
# ==========================================

# ==========================================
# STEP 3: FETCH STOCK VIDEOS & RE-ENCODE CLEANLY
# ==========================================


# ==========================================
# STEP 3: FETCH STOCK VIDEOS & RE-ENCODE CLEANLY
# ==========================================

# ==========================================
# STEP 3: FETCH STOCK VIDEOS & STRIP METADATA CLEANLY
# ==========================================


# ==========================================
# STEP 3: FETCH STOCK VIDEOS & STRIP DATA/METADATA
# ==========================================
import subprocess
import imageio_ffmpeg

def fetch_pixabay_clips(queries: list, video_index: int) -> list:
    print(f"\n[3/4] Fetching cinematic stock clips from Pixabay API...")
    clip_dir = f"output/stock_clips_{video_index}"
    os.makedirs(clip_dir, exist_ok=True)
    clip_paths = []

    if not PIXABAY_API_KEY:
        raise ValueError("PIXABAY_API_KEY is missing from your .env file!")

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    for idx, query in enumerate(queries, 1):
        url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={query}&per_page=3&safesearch=true"
        response = requests.get(url)
        
        if response.status_code == 200:
            data = response.json()
            if data.get("hits"):
                video_files = data["hits"][0]["videos"]
                video_url = video_files.get("large", video_files.get("medium"))["url"]

                raw_path = f"{clip_dir}/raw_scene_{idx}.mp4"
                clean_path = f"{clip_dir}/scene_{idx}.mp4"

                # Download raw file
                v_data = requests.get(video_url, stream=True)
                with open(raw_path, "wb") as f:
                    for chunk in v_data.iter_content(chunk_size=1024):
                        if chunk:
                            f.write(chunk)

                # -dn disables data streams completely, preventing tmcd crashes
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
                    print(f"      -> FFmpeg cleaning warning: {e}")
                    if os.path.exists(raw_path):
                        os.replace(raw_path, clean_path)

                clip_paths.append(clean_path)
                print(f"      -> Downloaded & completely cleaned scene {idx}: '{query}'")
                continue

        print(f"      -> Warning: Pixabay query '{query}' failed.")

    return clip_paths

# ==========================================
# STEP 4: ASSEMBLE VIDEO & UPLOAD TO YOUTUBE
# ==========================================
# ==========================================
# STEP 4: ASSEMBLE VIDEO & UPLOAD TO YOUTUBE
# ==========================================


# ==========================================
# STEP 4: ASSEMBLE 9:16 VERTICAL VIDEO & UPLOAD
# ==========================================
def build_video(audio_path: str, clip_paths: list, output_video: str = "output/final_video.mp4") -> str:
    print("\n[4/4] Assembling 9:16 vertical video for YouTube Shorts...")
    voice_audio = AudioFileClip(audio_path)
    total_duration = voice_audio.duration

    if not clip_paths:
        raise FileNotFoundError("No video clips were downloaded.")

    target_clip_duration = total_duration / len(clip_paths)
    video_clips = []

    for path in clip_paths:
        clip = VideoFileClip(path, audio=False)
        
        # 1. Resize height to 1920 while maintaining aspect ratio
        clip = clip.resized(height=1920)
        
        # 2. Center-crop the width to exactly 1080px for 9:16 vertical
        x_center = clip.w / 2
        x1 = x_center - 540
        x2 = x_center + 540
        clip = clip.cropped(x1=x1, y1=0, x2=x2, y2=1920)

        # 3. Loop or trim to match target scene duration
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
            afx.MultiplyVolume(0.12),
            afx.AudioFadeOut(2.0)
        ])
        final_audio = CompositeAudioClip([voice_audio, bgm])
    else:
        final_audio = voice_audio

    final_video = final_video.with_audio(final_audio)
    
    # Write final 1080x1920 vertical video
    final_video.write_videofile(
        output_video,
        fps=24,
        codec="libx264",
        audio_codec="aac",
        logger=None
    )
    print(f"      -> 9:16 Vertical video saved at {output_video}")
    return output_video




# To generate 19:9 format 
'''
def build_video(audio_path: str, clip_paths: list, output_video: str = "output/final_video.mp4") -> str:
    print("\n[4/4] Assembling video, voiceover, and background music...")
    voice_audio = AudioFileClip(audio_path)
    total_duration = voice_audio.duration

    if not clip_paths:
        raise FileNotFoundError("No video clips were downloaded.")

    target_clip_duration = total_duration / len(clip_paths)
    video_clips = []

    for path in clip_paths:
        # audio=False prevents FFmpeg from crashing on metadata / timecode streams
        clip = VideoFileClip(path, audio=False).resized((1920, 1080))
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
            afx.MultiplyVolume(0.12),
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
    print(f"      -> Final video saved at {output_video}")
    return output_video


def get_youtube_service():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return build("youtube", "v3", credentials=creds)
'''


def upload_to_youtube(video_path: str, plan: dict):
    print("\n[Uploading to YouTube as Private Draft]...")
    youtube = get_youtube_service()

    body = {
        "snippet": {
            "title": plan["title"],
            "description": plan["description"],
            "tags": plan["tags"],
            "categoryId": "27"
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": False
        }
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()

    print(f"\n[SUCCESS] Video uploaded! Video ID: {response['id']}")
    print(f"Review in Studio: https://studio.youtube.com/video/{response['id']}/edit")


# if __name__ == "__main__":
#     topics = ["How Chhatrapati Shivaji Maharaj built the Maratha Navy"]

#     for i, topic in enumerate(topics, 1):
#         try:
#             plan = generate_video_plan(topic)
#             audio_path = generate_voiceover(plan["narration"])
#             clips = fetch_pixabay_clips(plan["search_queries"], i)
#             video_path = build_video(audio_path, clips)
#             upload_to_youtube(video_path, plan)
#             print(f"✅ Done: {topic}")
#         except Exception as e:
#             print(f"❌ Error: {e}")


# ==========================================
# STEP 5: YOUTUBE UPLOAD
# ==========================================


def upload_to_youtube(video_path: str, plan: dict):
    print("\n[5/5] Uploading to YouTube as Private Draft...")
    
    # Ensure you have your client_secret.json in your directory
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
    
    body = {
        "snippet": {
            "title": plan["title"] + " #Shorts",
            "description": plan["description"] + "\n\n#History #Shorts #Documentary",
            "tags": plan["tags"] + ["Shorts", "HistoryShorts"],
            "categoryId": "27"  # Education category
        },
        "status": {
            "privacyStatus": "private",  # Uploads safely as private draft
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
            
    print(f"      -> Successfully uploaded! Video ID: {response.get('id')}")
    return response.get('id')



if __name__ == "__main__":
    topic = "The Rise of Maratha Naval Power"
    plan = generate_video_plan(topic)
    audio_path = generate_voiceover(plan["narration"])
    clip_paths = fetch_pixabay_clips(plan["search_queries"], video_index=1)
    final_video_path = build_video(audio_path, clip_paths)
    
    # This calls the upload function we just added
    upload_to_youtube(final_video_path, plan)
