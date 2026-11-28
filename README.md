
## — Automated YouTube Shorts Pipeline

An end-to-end Python automation pipeline built to generate, edit, and upload 9:16 vertical historical documentary Shorts to YouTube. The workflow takes raw historical topics or scripts, generates neural voiceovers, fetches and composites stock B-roll and custom visual assets, renders dynamic word-level captions, and uploads the finished video directly to YouTube.

## Features

* **Local LLM Script Parsing:** Uses Ollama (`llama3.2`) to structure historical narration and extract search keywords for visual B-roll.
* **Neural Voiceover Generation:** Synthesizes crisp, natural-sounding narration using Edge-TTS (with support for ElevenLabs audio assets).
* **Automated Visual Sourcing & Compositing:** Combines stock clips from the Pixabay Video API with local high-resolution historical imagery, applying smooth Ken Burns zoom motions and custom outro cards via MoviePy and FFmpeg.
* **Word-Level Dynamic Captions:** Transcribes generated audio using OpenAI Whisper to burn accurate, high-retention subtitles onto the 9:16 frame.
* **Automated YouTube Publishing:** Authenticates via OAuth 2.0 (`google-auth-oauthlib`) and uploads finished Shorts directly to YouTube via the YouTube Data API v3.

## Project Structure

```text
yt_automation/
├── assets/                   # Curated historical imagery & channel banners
│   ├── video_1/
│   ├── video_2/
│   └── video_3/
├── output/                   # Rendered MP4 videos and temporary build files (ignored by Git)
├── pipeline.py               # Main production automation script
├── pipeline_updated_Ollama.py # Local LLM-integrated pipeline variant
├── pipeline-gemini.py        # Gemini API pipeline variant
├── pipeline-old.py           # Legacy pipeline backup
├── script.txt                # Active narration script input
├── topics.txt                # Queue of historical video topics
├── outro.jpg                 # Channel end-card asset
├── .env                      # API keys and environment variables (ignored by Git)
├── client_secrets.json       # Google Cloud OAuth credentials (ignored by Git)
├── token.json                # Cached YouTube OAuth token (ignored by Git)
└── .gitignore                # Git exclusion rules

Prerequisites
Python 3.10+

FFmpeg installed and available in your system PATH (brew install ffmpeg on macOS)

Ollama installed locally with the llama3.2 model pulled (ollama pull llama3.2)

Pixabay API Key (free developer account)

Google Cloud Project with the YouTube Data API v3 enabled and Desktop OAuth 2.0 credentials downloaded

Setup & Installation : 
1. Clone the repository:
git clone [https://github.com/Sujit1043/yt_automation.git](https://github.com/Sujit1043/yt_automation.git)
cd yt_automation

2. Create and activate a virtual environment:
python3 -m venv venv
source venv/bin/activate

3. Install required Python packages:
pip install moviepy openai-whisper edge-tts requests python-dotenv google-api-python-client google-auth-oauthlib

4. Configure environment variables:
Create a .env file in the root directory and add your API key:PIXABAY_API_KEY=your_pixabay_api_key_here

5. Add YouTube API credentials:
Place your downloaded Google OAuth client file in the root directory and rename it to client_secrets.json.

Usage : 
1. Ensure Ollama is running in the background (ollama serve).

2. Add your desired historical topics to topics.txt or place a narration script in script.txt.

3. Run the main pipeline:
python pipeline.py

4. On the first run, a browser window will open asking you to authorize access to your YouTube channel. Once approved, token.json is saved locally for future automated uploads.

5. Rendered videos will be saved in output/ and uploaded to your YouTube channel.
