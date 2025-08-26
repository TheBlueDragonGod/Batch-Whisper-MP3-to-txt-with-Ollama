# -*- coding: utf-8 -*-
"""
Created on Thursday, 6/26/25

@author: Gabriel da Silva
"""

# --- Imports ---
import whisper
from pydub import AudioSegment
import subprocess
import os
import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox
from tqdm import tqdm
import shutil
from pathlib import Path
from time import sleep
from threading import Thread
import traceback
import json

CONFIG_FILE = Path(__file__).parent / "config.json"

# --- Helpers ---
# ----------------------------------------------------------------------------------------
def find_audio_files(directory=None):
    """Find all MP3 files in a directory or prompt user."""
    if directory is None:
        root = tk.Tk()
        root.withdraw()
        directory = filedialog.askdirectory(title="Select Directory with Audio Files")
        if not directory:
            print("No directory selected.")
            return []
        print(f"Selected directory: {directory}")

    try:
        files = [os.path.join(directory, f)
                 for f in os.listdir(directory)
                 if f.lower().endswith(".mp3")]
        print(f"Found {len(files)} MP3 files.")
        return files
    except Exception as e:
        print(f"Error listing files: {e}")
    return []

# ----------------------------------------------------------------------------------------
def clean_temp_file(path):
    """Delete a temporary file if it exists."""
    if os.path.exists(path):
        try:
            os.remove(path)
            print(f"Deleted temporary file: {path}")
        except OSError as e:
            print(f"Warning: Could not delete temp file {path}: {e}")

# ----------------------------------------------------------------------------------------
def verify_ollama_running():
    """Check if Ollama is running."""
    try:
        subprocess.run(["ollama", "status"], capture_output=True, check=True)
        return True
    except Exception:
        print("Ollama is not running or not installed.")
        return False

# ----------------------------------------------------------------------------------------
def get_installed_ollama_models():
    """Get a list of installed Ollama models."""
    try:
        result = subprocess.run(["ollama", "list"], capture_output=True, text=True, check=True)
        return [line.split()[0] for line in result.stdout.strip().splitlines() if line]
    except Exception as e:
        print(f"Could not retrieve Ollama models: {e}")
        return []

# ----------------------------------------------------------------------------------------
def run_ollama_with_prompt(transcript_path, ollama_model, prompt_file):
    """
    Runs Ollama with a selected prompt and transcript text.
    Saves AI output to a .response.txt file.
    """
    if not verify_ollama_running():
        print("Skipping Ollama generation due to missing service.")
        return

    try:
        user_prompt = Path(prompt_file).read_text(encoding="utf-8").strip()
        transcript_text = Path(transcript_path).read_text(encoding="utf-8")
        full_input = f"{user_prompt}\n\n{transcript_text}"

        print(f"Running Ollama model: {ollama_model}")
        result = None

        def run_model():
            nonlocal result
            result = subprocess.run(
                ["ollama", "run", ollama_model],
                input=full_input,
                text=True,
                capture_output=True,
                check=True
            )

        thread = Thread(target=run_model)
        thread.start()

        with tqdm(total=100, desc="Generating AI Response",
                  bar_format="{l_bar}{bar}| {elapsed}", ncols=75) as pbar:
            while thread.is_alive():
                sleep(0.2)
                pbar.update(min(1, 100 - pbar.n))
            pbar.update(100 - pbar.n)

        response_text = result.stdout
        response_file = transcript_path.with_suffix('.response.txt')
        response_file.write_text(response_text, encoding="utf-8")
        print(f"AI response saved to: {response_file}")

    except Exception as e:
        print(f"Error running Ollama: {e}")

# ----------------------------------------------------------------------------------------
def resolve_filename_conflict(path, suffix_format="_{:03d}"):
    """Resolve filename conflicts by appending a counter."""
    counter = 1
    new_path = path
    while new_path.exists():
        new_path = path.with_stem(f"{path.stem}{suffix_format.format(counter)}")
        counter += 1
        if counter > 100:
            raise RuntimeError(f"Too many conflicts for {path.name}")
    return new_path

# ----------------------------------------------------------------------------------------
def process_audio(audio_path, old_audio_dir, whisper_model, whisper_options, ollama_model, prompt_file):
    """
    Transcribes audio, saves transcript, and moves original file.
    """
    print(f"\nProcessing: {audio_path.name}")
    wav_path = audio_path.with_name(f"{audio_path.stem}_temp.wav")

    try:
        # Preprocess audio: normalize and convert to mono 16kHz
        print("Converting to WAV...")
        audio = AudioSegment.from_mp3(audio_path)
        audio = audio.set_channels(1).set_frame_rate(16000).normalize()
        audio.export(wav_path, format="wav")
        print(f"Conversion complete: {wav_path}")

        # Transcribe
        print("Transcribing audio...")
        result = whisper_model.transcribe(str(wav_path), **whisper_options)
        transcript_text = result["text"]
        print("Transcription complete.")

        # Save transcript
        transcript_path = audio_path.with_name(f"transcript_{audio_path.stem}.txt")
        transcript_path = resolve_filename_conflict(transcript_path)
        transcript_path.write_text(transcript_text, encoding="utf-8")
        print(f"Transcript saved: {transcript_path}")

        # Run Ollama
        run_ollama_with_prompt(transcript_path, ollama_model, prompt_file)

        # Move original MP3
        os.makedirs(old_audio_dir, exist_ok=True)
        dest_audio_path = Path(old_audio_dir) / audio_path.name
        dest_audio_path = resolve_filename_conflict(dest_audio_path)
        shutil.move(str(audio_path), dest_audio_path)
        print(f"Moved original file to: {dest_audio_path}")

    except Exception as e:
        print(f"Error processing {audio_path.name}: {e}")
        traceback.print_exc()
    finally:
        clean_temp_file(wav_path)

# ----------------------------------------------------------------------------------------
def numbered_selection(title, options, descriptions=None, default_index=0):
    """
    Show a numbered selection dialog and return chosen option.
    """
    message = f"{title}\n\n"
    for i, opt in enumerate(options, 1):
        desc = f" - {descriptions[i-1]}" if descriptions else ""
        message += f"{i}. {opt}{desc}\n"
    message += f"\nEnter number (1-{len(options)}):"

    while True:
        root = tk.Tk()
        root.withdraw()
        choice = simpledialog.askstring(title, message)
        if choice is None:
            print(f"No selection. Using default: {options[default_index]}")
            return options[default_index]
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return options[int(choice)-1]
        messagebox.showerror("Invalid Input", "Please enter a valid number.")

# ----------------------------------------------------------------------------------------
def load_or_create_config():
    """
    Load saved settings from config.json or create new ones.
    """
    if CONFIG_FILE.exists():
        use_saved = messagebox.askyesno(
            "Use Saved Settings?",
            "A previous configuration was found.\n\nDo you want to use it?"
        )
        if use_saved:
            print("Loading settings from config.json...")
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        print("User chose to select new settings.")
    return create_new_config()

# ----------------------------------------------------------------------------------------
def create_new_config():
    """Run interactive prompts and save new settings to config.json."""
    whisper_models = ["tiny", "base", "small", "medium", "large"]
    model_descriptions = [
        "Fastest but least accurate (for quick drafts)",
        "Balanced speed and quality (default)",
        "Good balance, moderate accuracy",
        "High quality, slower on CPU",
        "Best quality, very slow without GPU"
    ]
    whisper_model_name = numbered_selection("Select Whisper Model", whisper_models, model_descriptions, default_index=1)

    beam_options = ["Greedy Decoding", "Beam Size 5", "Beam Size 10"]
    beam_values = [None, 5, 10]
    selected_beam = numbered_selection("Select Decoding Strategy", beam_options, default_index=1)
    beam_size = beam_values[beam_options.index(selected_beam)]

    language = simpledialog.askstring(
        "Language Selection",
        "Enter 2-letter language code (e.g., 'en', 'es', 'pt') or leave blank for auto-detect:"
    )
    language = language.strip().lower() if language else None

    prompt_file = filedialog.askopenfilename(
        title="Select Prompt File for Ollama",
        filetypes=[("Text Files", "*.txt")]
    )
    if not prompt_file:
        messagebox.showerror("Error", "No prompt file selected. Exiting.")
        exit(1)

    installed_models = get_installed_ollama_models() or ["llama3"]
    ollama_model = numbered_selection("Select Ollama Model", installed_models, default_index=0)

    config = {
        "whisper_model": whisper_model_name,
        "beam_size": beam_size,
        "language": language,
        "ollama_model": ollama_model,
        "prompt_file": prompt_file
    }
    CONFIG_FILE.write_text(json.dumps(config, indent=2), encoding="utf-8")
    print("New configuration saved to config.json.")
    return config

# ----------------------------------------------------------------------------------------
def main():
    """Main function to orchestrate audio processing."""
    config = load_or_create_config()

    print(f"Loading Whisper model: {config['whisper_model']}")
    whisper_model = whisper.load_model(config['whisper_model'])
    whisper_options = {
        "fp16": False,
        "beam_size": config['beam_size'],
        "language": config['language'],
        "word_timestamps": True
    }
    print("Whisper model loaded successfully.")

    audio_files = find_audio_files()
    if not audio_files:
        print("No audio files selected. Exiting.")
        return

    root = tk.Tk()
    root.withdraw()
    old_audio_dir = filedialog.askdirectory(title="Select Directory to Move Processed Audio Files")
    if not old_audio_dir:
        print("No destination directory selected. Exiting.")
        return

    print(f"Processed files will be moved to: {old_audio_dir}")

    for audio_file in tqdm(audio_files, desc="Processing Audio Files", unit="file"):
        process_audio(Path(audio_file), old_audio_dir, whisper_model, whisper_options, config['ollama_model'], config['prompt_file'])

# ----------------------------------------------------------------------------------------
if __name__ == "__main__":
    main()
